"""只读数据金标：由参照实现在出题时生成，只含数据，不含源码。请勿修改。"""
import base64 as _b64
import marshal as _m
import zlib as _z

_PAYLOAD = (
    b"eNoBewCE//vaBnZhbHVlc1sMAAAAZ0xAbOeSXeg/Z5NVFYbcchhAZ1jnSU1nurW/Z3lc7wCFuR7AZysOcG5NSxnAZ3OKYIewLiVA"
    b"Z8G5wsQQAyZAZ/CQmV4SNA5AZzJhnTLtbR/AZ5DLB/pESAPAZ2ykk9NPjCTAZ3IGK1/k5hRAMIryNA0="
)

DATA = _m.loads(_z.decompress(_b64.b64decode(_PAYLOAD)))
