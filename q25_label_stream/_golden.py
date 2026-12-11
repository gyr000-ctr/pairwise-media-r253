"""只读数据金标：由参照实现在出题时生成，只含数据，不含源码。请勿修改。"""
import base64 as _b64
import marshal as _m
import zlib as _z

_PAYLOAD = (
    b"eNp9U0kOwjAMLJQghMRDcrPjdHsOB8QNocCNn/IUuOCSuLgl7aXLjD2dsdP3c3O7HK+P1/Z0uQM5u3qZ+/EMmIDalqEsiiKiLt58"
    b"JLEdkRS2/XOkKrtWVBVRQLv5omHXX/rysB96gOViOQQzoWpuPPTYuDuyzrOPL2uETURtV0oFnaiYnArNqCBxlt3YENaMTUw6NxJQ"
    b"yh3bMMMrVTN12LDokDJhwL0/L+TTXFUbdeJPfbIVKYU1S0MkzHSgNbmBqdDUcJgcgd2/U3AzxU6Oi4oKINhvdFCJSbUezxNSOdql"
    b"lOBFQIkSpywXU0L3vxkiOQJqPZAZIqS/ZHpeELUAwAd7G7Z8"
)

DATA = _m.loads(_z.decompress(_b64.b64decode(_PAYLOAD)))
