import shutil
import subprocess
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from backend.csi_parser import parse
from backend.check_receiver import measure, parse_diagnostics
from backend.serial_reader import Simulator
from backend.setup_wifi import encode_setup, join, wait_for_receiver

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not shutil.which("gcc"), reason="native C compiler unavailable")
def test_firmware_wire_compatibility(tmp_path):
    binary = tmp_path / "test_protocol.exe"
    subprocess.run(["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-I",
                    str(ROOT / "firmware/esp32-csi/main"), str(ROOT / "tests/firmware_protocol.c"),
                    "-o", str(binary)], check=True)
    result = subprocess.run([binary], input=encode_setup("test room","01234567"),
                            capture_output=True, check=True)
    first, worst = [parse(line) for line in result.stdout.decode().splitlines()]
    assert (first.seq,first.timestamp,first.channel,first.rssi,first.noise)==(42,2**32-1,11,-51,-93)
    assert first.amplitudes.tolist()==[5]*62
    assert worst.amplitudes[0] == pytest.approx(128*2**.5)


def test_provisioning():
    port = Mock()
    port.read_until.side_effect = [b"boot", b"CDPR_READY_V1\r\n", b"CDPR_JOINING",
                                   b"CDPR_CONNECTED", Simulator().line().encode()]
    port.write.side_effect = len
    assert wait_for_receiver(port)
    port.write.assert_not_called()
    assert join(port,"test room","01234567").seq==0
    port.write.assert_called_once_with(b"CDPR1 7465737420726f6f6d 3031323334353637\n")


def test_ignore_wrong_firmware():
    port = Mock()
    with pytest.raises(RuntimeError):
        wait_for_receiver(port, seconds=0)
    port.write.assert_not_called()
    port.read_until.return_value = Simulator().line().encode()
    assert not wait_for_receiver(port)
    port.write.assert_not_called()


@pytest.mark.parametrize("ssid,password",[("", "a"*8),("漢"*11, "a"*8),("abc","abc"),
                                          ("abc","a"*64),("abc","x\0zxxxxx")])
def test_reject_invalid_credentials(ssid,password):
    port = Mock()
    with pytest.raises(ValueError):
        join(port, ssid, password)
    port.write.assert_not_called()


def test_live_checker_counts_gaps_and_drops_without_logging_data():
    simulator = Simulator()
    inputs = [simulator.line().encode() for _ in range(40)]
    inputs[2] = b"CSI_DATA,broken"
    inputs[9] = inputs[5]
    port = Mock()
    clock = [0.]
    def receive(*args):
        clock[0] += .05
        return inputs.pop(0) + b"\n"
    port.read.side_effect = receive
    with patch("backend.check_receiver.time.monotonic", lambda: clock[0]):
        result = measure(port, 2)
    assert result["valid"] == 39 and result["rejected"] == 1
    assert result["sequence_restarts"] == 1 and result["skipped_sequences"] == 5
    assert not result["stream_ok"] and "bins" not in result
    port.write.assert_not_called()


def test_setup_failure_does_not_echo_serial_data():
    port = Mock()
    port.write.side_effect = len
    port.read_until.side_effect = [b"unrecognized diagnostic", b"CDPR_JOIN_FAILED"]
    with pytest.raises(RuntimeError, match="Join failed") as exc:
        join(port, "demo network", "demo key")
    assert "demo" not in str(exc.value) and "diagnostic" not in str(exc.value)


def test_only_numeric_diagnostics_are_accepted():
    assert parse_diagnostics(b"CDPR_LINK,520,508,12") == {
        "callbacks":520, "to_station":508, "from_bssid":12}
    assert parse_diagnostics(b"CDPR_STATS,45,1,43,2,1,0") == {
        "ping_replies":45, "ping_timeouts":1, "ap_frames":43,
        "short_frames":2, "rx_errors":1, "queue_drops":0}
    assert parse_diagnostics(b"CDPR_STATS,1,2,3,4,5,bad") is None
    assert parse_diagnostics(b"CDPR_STATS,1,2,3") is None


def test_profile_handover_and_fragmented_serial():
    from backend.check_receiver import select_profile
    port = Mock()
    port.read.side_effect = [b"CDPR_PRO", b"FILE,0\n", b"CDPR_SWITCHING\nCDPR_PROFILE,3\n"]
    select_profile(port,3)
    port.write.assert_called_once_with(b"CDPR_MODE 3\n")
    with pytest.raises(ValueError):
        select_profile(port,6)


def test_profile_change_requires_receiver():
    from backend.check_receiver import select_profile
    port=Mock()
    port.read.return_value=b"CDPR_READY_V1\n"
    with pytest.raises(RuntimeError):
        select_profile(port,1)
    port.write.assert_not_called()


def test_link_only_accepts_local_private_peer():
    from types import SimpleNamespace
    import socket
    from backend.link_traffic import local_endpoint
    local = SimpleNamespace(family=socket.AF_INET, address="192.168.17.3", netmask="255.255.255.0")
    with patch("backend.link_traffic.psutil.net_if_addrs",return_value={"Wi-Fi":[local]}):
        assert local_endpoint(b"192.168.17.4")==("192.168.17.3","192.168.17.4")
        for addr in (b"127.0.0.1",b"224.0.0.1",b"192.168.17.0",b"192.168.17.255",
                     b"192.168.17.3",b"10.0.0.1",b"example.com",b"8.8.8.8",b"169.254.1.4"):
            assert local_endpoint(addr) is None


def test_link_traffic_requires_matching_usb_handshake():
    from backend.link_traffic import LinkTraffic
    stream = Mock()
    with patch("backend.link_traffic.local_endpoint",return_value=("192.168.17.3","192.168.17.4")) as endpoint:
        with patch("backend.link_traffic.threading.Thread") as thread:
            with LinkTraffic(stream) as link:
                assert not link.observe(b"CDPR_SELF,192.168.17.4")
                endpoint.assert_not_called()
                stream.write.assert_not_called()
                assert not link.observe(b"CDPR_PROFILE,0")
                stream.write.assert_called_once_with(b"CDPR_SELF\n")
                assert link.observe(b"CDPR_SELF,192.168.17.4")
                endpoint.assert_called_once_with(b"192.168.17.4")
                thread.return_value.start.assert_called_once()
                assert not link.observe(b"CDPR_LINK_LOST")
            assert link.stop.is_set()
