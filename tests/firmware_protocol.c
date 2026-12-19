#include "protocol.h"
#include <assert.h>

int main(void) {
    char cmd[CONFIG_CAPACITY];
    uint8_t ssid[32]={0}, key[64]={0};
    assert(fgets(cmd,sizeof cmd,stdin));
    cmd[strcspn(cmd,"\r\n")]=0;
    assert(parse_setup(cmd,ssid,key));
    assert(!strcmp((char*)ssid,"test room"));
    assert(!strcmp((char*)key,"01234567"));
    assert(!parse_setup("CDPR1 01 6566",ssid,key));
    assert(!parse_setup("CDPR1 11 0123456789abcdef00",ssid,key));
    assert(!parse_setup("CDPR1 xx 0123456789abcdef",ssid,key));
    assert(!parse_setup("HELLO",ssid,key));
    sample_t s={.sequence=42,.timestamp=0xffffffff,.rssi=-51,.noise=-93,.channel=11,
                .invalid=1,.sig_len=92,.mode=1,.rate=11};
    for(int i=0;i<CSI_BYTES;i++) s.data[i]=(i%2)?-4:3;
    char row[ROW_CAPACITY];
    assert(format_row(row,16,&s)==-1);
    assert(format_row(row,sizeof row,&s)>0);
    fputs(row,stdout);
    memset(s.data,0x80,CSI_BYTES);
    assert(format_row(row,sizeof row,&s)>0);
    fputs(row,stdout);
    return 0;
}
