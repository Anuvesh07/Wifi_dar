// CDPR receiver for ESP32. Uses the router-ping approach of Espressif esp-csi.
#include "protocol.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "driver/uart.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "ping/ping_sock.h"

#if !CONFIG_IDF_TARGET_ESP32 || !CONFIG_ESP_WIFI_CSI_ENABLED
#error CDPR requires the classic ESP32 target and CSI support
#endif

#define PORT UART_NUM_0
#define ONLINE BIT0
#define LOST BIT1
static EventGroupHandle_t link_events;
static QueueHandle_t samples;
static uint8_t ap[6], station[6];
static portMUX_TYPE ap_lock = portMUX_INITIALIZER_UNLOCKED;
// One writer for each monotonically increasing diagnostic counter.
static volatile uint32_t ping_ok, ping_timeout, from_ap, short_frame, bad_rx, dropped;
static volatile uint32_t callbacks_seen, addressed_to_station, source_is_ap;
static unsigned profile;

static void reply(esp_ping_handle_t handle, void *ctx) { ping_ok++; }
static void timeout(esp_ping_handle_t handle, void *ctx) { ping_timeout++; }

static void status(const char *line) {
    uart_write_bytes(PORT, line, strlen(line));
}

static void clear_bytes(void *data, size_t n) {
    volatile uint8_t *p=data;
    while (n--) *p++=0;
}

static void on_link(void *ctx, esp_event_base_t base, int32_t id, void *data) {
    if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        xEventGroupClearBits(link_events, LOST);
        xEventGroupSetBits(link_events, ONLINE);
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        xEventGroupClearBits(link_events, ONLINE);
        xEventGroupSetBits(link_events, LOST);
    }
}

static void on_csi(void *ctx, wifi_csi_info_t *info) {
    static uint32_t seq;
    static int64_t last;
    if (!info || !info->buf) return;
    callbacks_seen++;
    portENTER_CRITICAL(&ap_lock);
    // A bridge or mesh can present a different source MAC for the IP gateway.
    // Remain in ordinary STA mode. Prefer unicast addressed to our own board.
    bool ours = memcmp(info->dmac, station, sizeof station) == 0;
    bool direct = memcmp(info->mac, ap, sizeof ap) == 0;
    portEXIT_CRITICAL(&ap_lock);
    if (ours) addressed_to_station++;
    if (direct) source_is_ap++;
    if (!ours) return;
    from_ap++;
    if (info->len < CSI_BYTES) { short_frame++; return; }
    if (info->rx_ctrl.rx_state) { bad_rx++; return; }
    // Bound UART workload even when other traffic crosses this link.
    int64_t now=esp_timer_get_time();
    if (now-last < 10000) return;
    last=now;
    const wifi_pkt_rx_ctrl_t *r=&info->rx_ctrl;
    sample_t s={
        .sequence=seq++, .timestamp=r->timestamp, .rssi=r->rssi, .rate=r->rate,
        .mode=r->sig_mode, .mcs=r->mcs, .bw=r->cwb, .smoothing=r->smoothing,
        .sounding=r->not_sounding, .aggregation=r->aggregation, .stbc=r->stbc,
        .fec=r->fec_coding, .sgi=r->sgi, .noise=r->noise_floor, .ampdu=r->ampdu_cnt,
        .channel=r->channel, .secondary=r->secondary_channel, .ant=r->ant,
        .sig_len=r->sig_len, .invalid=info->first_word_invalid
    };
    memcpy(s.data, info->buf, CSI_BYTES);
    // Only copy CSI and radio metadata, never packet contents or identifiers.
    if (xQueueSend(samples, &s, 0) != pdTRUE) dropped++;
}

static void transmit(void *ctx) {
    char row[ROW_CAPACITY];
    sample_t sample;
    for (;;) {
        if (xQueueReceive(samples, &sample, portMAX_DELAY)) {
            int n=format_row(row, sizeof row, &sample);
            if (n > 0) uart_write_bytes(PORT, row, n);
        }
    }
}

static void configure(void) {
    char cmd[CONFIG_CAPACITY]={0};
    size_t n=0;
    bool bad=false;
    int64_t next=0;
    for (;;) {
        if (esp_timer_get_time() >= next) {
            status("CDPR_READY_V1\n");
            next=esp_timer_get_time()+1000000;
        }
        uint8_t c;
        if (uart_read_bytes(PORT, &c, 1, pdMS_TO_TICKS(100)) != 1) continue;
        if (c=='\r') continue;
        if (c!='\n') {
            if (n+1<sizeof cmd && c>=32 && c<=126) cmd[n++]=c;
            else bad=true;
            continue;
        }
        wifi_config_t cfg={0};
        cfg.sta.threshold.authmode=WIFI_AUTH_WPA2_PSK;
        cfg.sta.pmf_cfg.capable=true;
        bool ok=!bad && parse_setup(cmd,cfg.sta.ssid,cfg.sta.password);
        clear_bytes(cmd,sizeof cmd);
        n=0;
        bad=false;
        if (ok) ok=esp_wifi_set_config(WIFI_IF_STA,&cfg)==ESP_OK;
        clear_bytes(&cfg,sizeof cfg);
        if (ok) {
            status("CDPR_JOINING\n");
            return;
        }
        status("CDPR_BAD_CONFIG\n");
    }
}

static void stream_until_lost(esp_netif_t *netif) {
    wifi_ap_record_t record;
    esp_netif_ip_info_t ip;
    if (esp_wifi_sta_get_ap_info(&record)!=ESP_OK ||
        esp_netif_get_ip_info(netif,&ip)!=ESP_OK || !ip.gw.addr) {
        status("CDPR_NO_GATEWAY\n");
        return;
    }
    portENTER_CRITICAL(&ap_lock);
    memcpy(ap,record.bssid,sizeof ap);
    portEXIT_CRITICAL(&ap_lock);
    // No raw packet handler. Only CSI for this board's own unicast traffic
    // is accepted, including during the optional ESP-IDF CSI receive mode.
    if (profile==2 || profile==5) {
        wifi_promiscuous_filter_t filter={.filter_mask=WIFI_PROMIS_FILTER_MASK_DATA};
        ESP_ERROR_CHECK(esp_wifi_set_promiscuous_filter(&filter));
        ESP_ERROR_CHECK(esp_wifi_set_promiscuous(true));
    }
    wifi_csi_config_t settings={
        .lltf_en=true, .htltf_en=profile!=1, .stbc_htltf2_en=profile!=1,
        .ltf_merge_en=true, .channel_filter_en=true, .manu_scale=profile==1, .shift=1
    };
    ESP_ERROR_CHECK(esp_wifi_set_csi_config(&settings));
    ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(on_csi,NULL));
    ESP_ERROR_CHECK(esp_wifi_set_csi(true));
    esp_ping_config_t ping=ESP_PING_DEFAULT_CONFIG();
    ping.target_addr.type=ESP_IPADDR_TYPE_V4;
    ping.target_addr.u_addr.ip4.addr=ip.gw.addr;
    ping.count=ESP_PING_COUNT_INFINITE;
    ping.data_size=profile==1 ? 1 : 512;
    ping.task_stack_size=4096;
    ping.interval_ms=50;
    ping.timeout_ms=100;
    esp_ping_callbacks_t callbacks={.on_ping_success=reply,.on_ping_timeout=timeout};
    esp_ping_handle_t handle=NULL;
    ESP_ERROR_CHECK(esp_ping_new_session(&ping,&callbacks,&handle));
    ESP_ERROR_CHECK(esp_ping_start(handle));
    status("CDPR_CONNECTED\n");
    while (!(xEventGroupWaitBits(link_events,LOST,pdFALSE,pdFALSE,pdMS_TO_TICKS(2000)) & LOST)) {
        char line[128];
        int count=uart_read_bytes(PORT,line,sizeof line-1,0);
        if (count>0) {
            line[count]=0;
            if (count==12 && !strncmp(line,"CDPR_MODE ",10) && line[10]>='0' &&
                line[10]<='5' && line[11]=='\n') {
                profile=(unsigned)(line[10]-'0');
                status("CDPR_SWITCHING\n");
                break;
            }
            if (!strcmp(line,"CDPR_SELF\n")) {
                snprintf(line,sizeof line,"CDPR_SELF," IPSTR "\n",IP2STR(&ip.ip));
                status(line);
            }
        }
        snprintf(line,sizeof line,"CDPR_PROFILE,%u\n",profile);
        status(line);
        snprintf(line,sizeof line,"CDPR_STATS,%lu,%lu,%lu,%lu,%lu,%lu\n",
            (unsigned long)ping_ok,(unsigned long)ping_timeout,(unsigned long)from_ap,
            (unsigned long)short_frame,(unsigned long)bad_rx,(unsigned long)dropped);
        status(line);
        snprintf(line,sizeof line,"CDPR_LINK,%lu,%lu,%lu\n",
            (unsigned long)callbacks_seen,(unsigned long)addressed_to_station,
            (unsigned long)source_is_ap);
        status(line);
    }
    esp_wifi_set_csi(false);
    esp_wifi_set_promiscuous(false);
    esp_ping_stop(handle);
    esp_ping_delete_session(handle);
    xQueueReset(samples);
    status("CDPR_LINK_LOST\n");
}

void app_main(void) {
    const uart_config_t uart={
        .baud_rate=921600, .data_bits=UART_DATA_8_BITS, .parity=UART_PARITY_DISABLE,
        .stop_bits=UART_STOP_BITS_1, .flow_ctrl=UART_HW_FLOWCTRL_DISABLE,
        .source_clk=UART_SCLK_DEFAULT
    };
    ESP_ERROR_CHECK(uart_param_config(PORT,&uart));
    ESP_ERROR_CHECK(uart_driver_install(PORT,1024,4096,0,NULL,0));
    samples=xQueueCreate(12,sizeof(sample_t));
    link_events=xEventGroupCreate();
    ESP_ERROR_CHECK(samples && link_events ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreate(transmit,"csi_uart",4096,NULL,4,NULL)==pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_t *netif=esp_netif_create_default_wifi_sta();
    ESP_ERROR_CHECK(netif ? ESP_OK : ESP_ERR_NO_MEM);
    wifi_init_config_t init=WIFI_INIT_CONFIG_DEFAULT();
    init.nvs_enable=0;
    // Keep individual router replies observable, as in csi_recv_router.
    init.ampdu_rx_enable=0;
    init.ampdu_tx_enable=0;
    init.rx_ba_win=0;
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT,WIFI_EVENT_STA_DISCONNECTED,on_link,NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT,IP_EVENT_STA_GOT_IP,on_link,NULL));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_get_mac(WIFI_IF_STA,station));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    for (;;) {
        configure();
        unsigned failures=0;
        while (failures<4) {
            uint8_t protocols=WIFI_PROTOCOL_11B | WIFI_PROTOCOL_11G;
            if (profile!=3) protocols |= WIFI_PROTOCOL_11N;
            ESP_ERROR_CHECK(esp_wifi_set_protocol(WIFI_IF_STA,protocols));
            if (profile!=3) {
                wifi_bandwidth_t bw=(profile==4 || profile==5) ? WIFI_BW_HT40 : WIFI_BW_HT20;
                ESP_ERROR_CHECK(esp_wifi_set_bandwidth(WIFI_IF_STA,bw));
            }
            xEventGroupClearBits(link_events,ONLINE|LOST);
            if (esp_wifi_connect()==ESP_OK) {
                EventBits_t bits=xEventGroupWaitBits(link_events,ONLINE|LOST,pdFALSE,pdFALSE,pdMS_TO_TICKS(15000));
                if (bits & ONLINE) {
                    failures=0;
                    stream_until_lost(netif);
                }
            }
            esp_wifi_disconnect();
            failures++;
            vTaskDelay(pdMS_TO_TICKS(1000));
        }
        wifi_config_t empty={0};
        esp_wifi_set_config(WIFI_IF_STA,&empty);
        status("CDPR_JOIN_FAILED\n");
    }
}
