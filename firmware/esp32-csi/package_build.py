"""Validate the ESP32 release and package only public build artifacts."""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED


def check_image(data):
    if (len(data) < 64 or data[0] != 0xe9 or data[2:4] != b"\x02\x20"
            or data[12:14] != b"\0\0" or data[23] != 1):
        raise ValueError("Expected a classic ESP32 4 MB DIO 40 MHz image with an appended hash")
    if hashlib.sha256(data[:-32]).digest() != data[-32:]:
        raise ValueError("Image hash mismatch")


def package(folder, destination):
    args = json.loads((folder / "flasher_args.json").read_text())
    project = json.loads((folder / "project_description.json").read_text())
    files = {"0x1000":"bootloader/bootloader.bin","0x8000":"partition_table/partition-table.bin",
             "0x10000":"cdpr_csi.bin"}
    if (args["flash_files"] != files or args["extra_esptool_args"]["chip"] != "esp32"
            or project["target"] != "esp32" or project["project_name"] != "cdpr_csi"):
        raise ValueError("Unexpected target or layout")
    content = {name: (folder / name).read_bytes() for name in files.values()}
    boot, table, app = content.values()
    check_image(boot)
    check_image(app)
    if len(boot)>0x7000 or len(table)>0x1000:
        raise ValueError("Region overlap")
    entries = [struct.unpack_from("<HBBII", table, i) for i in range(0,len(table),32)]
    factory = [size for magic,kind,subtype,offset,size in entries
               if (magic,kind,subtype,offset)==(0x50aa,0,0,0x10000)]
    if len(factory)!=1 or not len(app)<=factory[0]<=0x3f0000:
        raise ValueError("Invalid factory partition")
    release = {"project":"cdpr_csi", "target":"esp32", "flash_mb":4,
               "version":project["project_version"], "idf":project["git_revision"],
               "uart_baud":921600, "files":files, "sha256":{}}
    root = Path(__file__).resolve().parents[2]
    for name in ("backend/__init__.py", "backend/setup_wifi.py", "backend/serial_reader.py",
                 "backend/check_receiver.py", "backend/csi_parser.py", "backend/link_traffic.py",
                 "Set up CDPR Wi-Fi.cmd", "requirements.txt"):
        content[name] = (root / name).read_bytes()
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "documentation/licenses/dashboard.txt",
                 "documentation/licenses/esp-idf.txt"):
        content[name] = (root / name).read_bytes()
    content["README.md"] = Path(__file__).with_name("README.md").read_bytes()
    for name, data in content.items():
        release["sha256"][name]=hashlib.sha256(data).hexdigest()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as z:
        for name, data in content.items():
            z.writestr(name,data)
        z.writestr("manifest.json", json.dumps(release, indent=2))
    with ZipFile(destination) as z:
        if z.testzip() or any(z.read(name)!=value for name,value in content.items()):
            raise ValueError("Archive check failed")
    print(destination, hashlib.sha256(destination.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    package(args.folder,args.destination)
