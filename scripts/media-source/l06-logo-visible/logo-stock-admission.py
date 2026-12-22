"""Use the exact existing receipt job name: never invent a numeric job ID."""
from dataclasses import dataclass
from pathlib import Path
from runpy import run_path
import os,re
D=Path(__file__).parent
F=run_path(str(D/"owned_frame.py"))
SERIAL="emulator-5554"
PLATFORM=("30","1","libndk_translation.so","1")

@dataclass(frozen=True)
class Admission:
    abi:str
    sdk:Path
    install_hash:str
    run:str
    attempt:str
    source:str
    job:str
    isolated:bool

def admitted(scope,serial,platform,net):
    if (type(scope) is not Admission or scope.abi!="arm64-v8a"
        or scope.attempt!="1" or scope.job!="android-test" or scope.isolated is not True
        or type(scope.run) is not str or not re.fullmatch("[1-9][0-9]{1,20}",scope.run)
        or type(scope.source) is not str or not re.fullmatch("[a-f0-9]{40}",scope.source)
        or type(scope.install_hash) is not str or not re.fullmatch("[a-f0-9]{64}",scope.install_hash)
        or not isinstance(scope.sdk,Path) or not scope.sdk.is_absolute()
        or serial!=SERIAL or platform!=PLATFORM or set(net)!={"lo"}):
        raise ValueError("L06_LOGO_NAMED_STOCK_ADMISSION")
    return scope.sdk/"platform-tools"/"adb"

def capture(scope,serial,platform,g,end,*,clock,interfaces,reader=F["runner_png"]):
    path=admitted(scope,serial,platform,interfaces())
    if not path.is_file() or path.is_symlink() or not os.access(path,os.X_OK) or not .25<end-clock()<=1.05:
        raise ValueError("L06_LOGO_NAMED_STOCK_CAMERA_UNWITNESSED")
    return reader((str(path),"-s",SERIAL,"exec-out","screencap","-p"),end,clock=clock)
