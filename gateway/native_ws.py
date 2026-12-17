"""Transport for iex_feed.session. No persistent credential storage."""
import ctypes as c
from pathlib import Path

lib=c.CDLL(str(Path(__file__).with_name("ws_client.so")))
lib.qd_open.argtypes=[c.c_char_p]
lib.qd_open.restype=c.c_void_p
lib.qd_close.argtypes=[c.c_void_p]
lib.qd_close.restype=None
lib.qd_send.argtypes=[c.c_void_p,c.c_char_p,c.c_size_t]
lib.qd_send.restype=c.c_bool
lib.qd_recv.argtypes=[c.c_void_p,c.c_void_p,c.c_size_t,c.c_int]
lib.qd_recv.restype=c.c_int


class Connection:
    def __init__(self,url):
        self.buf=c.create_string_buffer(2**20)
        self.handle=lib.qd_open(url.encode())
        if not self.handle:
            raise ConnectionError("Check libcurl WSS support and connectivity")

    def __enter__(self):
        return self

    def __exit__(self,*args):
        lib.qd_close(self.handle)
        self.handle=None

    def send(self,message):
        payload=message.encode()
        if not self.handle or not lib.qd_send(self.handle,payload,len(payload)):
            raise ConnectionError()

    def recv(self,timeout):
        if not self.handle:
            raise ConnectionError()
        n=lib.qd_recv(self.handle,self.buf,len(self.buf),int(timeout*1000))
        if n<0:
            raise ConnectionError()
        if n==0:
            raise TimeoutError()
        return self.buf[:n]


def connect(url,**kwargs):
    if url!="wss://stream.data.alpaca.markets/v2/iex":
        raise ValueError("Unsupported feed")
    return Connection(url)
