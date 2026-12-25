"""Per-user Windows credential protection for the local backup repository."""
from pathlib import Path
import ctypes
from ctypes import wintypes
import os,json,secrets
HOME=Path(os.environ['LOCALAPPDATA'])/'AI-Berkshire/backup'
TOOL=Path(os.environ['LOCALAPPDATA'])/'AI-Berkshire/tools/restic-0.20.0/restic.exe'
PASSWORD=HOME/'repository-password.dpapi'
CONFIG=HOME/'repository.json'
class Blob(ctypes.Structure):
    _fields_=[('size',wintypes.DWORD),('data',ctypes.POINTER(ctypes.c_ubyte))]
def protect(raw,encrypt):
    buf=ctypes.create_string_buffer(raw);source=Blob(len(raw),ctypes.cast(buf,ctypes.POINTER(ctypes.c_ubyte)));dest=Blob()
    crypt=ctypes.windll.crypt32
    if encrypt:ok=crypt.CryptProtectData(ctypes.byref(source),'AI Berkshire backup',None,None,None,1,ctypes.byref(dest))
    else:ok=crypt.CryptUnprotectData(ctypes.byref(source),None,None,None,None,1,ctypes.byref(dest))
    if not ok:raise OSError('无法读取当前用户的本机备份凭据')
    try:return ctypes.string_at(dest.data,dest.size)
    finally:ctypes.windll.kernel32.LocalFree(dest.data)
def password():
    return protect(PASSWORD.read_bytes(),False).decode('ascii')
def create():
    HOME.mkdir(parents=True,exist_ok=True)
    recovery=Path.home()/'Documents/InvestmentBackupRecovery/restic-recovery.txt'
    if PASSWORD.exists():
        password()
        if not recovery.exists():raise OSError('已有凭据但缺少恢复密钥文件，请保留现有凭据')
        return recovery
    key=secrets.token_urlsafe(36)
    recovery.parent.mkdir(parents=True,exist_ok=True)
    # This file stays outside the workspace and the F-drive repository.
    if recovery.exists():raise OSError('恢复密钥文件已存在，未覆盖')
    recovery.write_text('AI Berkshire F盘备份恢复信息\n\n仓库位置  F:\\InvestmentDataBackup\\restic-repository\n工具  restic 0.20.0（官方 https://restic.net ）\n\n恢复密码（请保管在与移动硬盘不同的位置）\n'+key+'\n\n此密码是解密备份所必需的。电脑或Windows账户丢失后，可在其他电脑用官方Restic及此密码恢复。\n本机通常使用DPAPI自动解密，无需手工输入。不要上传到聊天或代码仓库。\n\n恢复示例（手工输入密码）\nrestic -r F:\\InvestmentDataBackup\\restic-repository snapshots\nrestic -r F:\\InvestmentDataBackup\\restic-repository restore latest --target D:\\RestoredInvestmentData\n\n恢复目录中的 D/InvestmentData/Lixinger/Parquet 和 Filings 为原始数据。\n恢复目录中的 D/InvestmentData/Backup/ResticMeta/index.sqlite3 为对应一致性数据库副本。\n先在新目录核对恢复结果，再安排替换主库。\n',encoding='utf8')
    PASSWORD.write_bytes(protect(key.encode('ascii'),True))
    assert password()==key
    return recovery
def env():
    out=os.environ.copy()
    for k in list(out):
        if k.startswith('RESTIC_'):out.pop(k,None)
    out.update(RESTIC_PASSWORD=password(),RESTIC_CACHE_DIR=str(HOME/'cache'))
    return out
if __name__=='__main__':
    p=create();print('本机加密凭据已建立。恢复信息保存于',p)
