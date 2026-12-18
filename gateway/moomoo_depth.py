"""QuantDesk local, read-only US equities viewer. Requires signed-in local OpenD."""
import argparse
from datetime import datetime
from decimal import Decimal
from queue import Queue, Empty
from threading import Thread, Event
import time
from zoneinfo import ZoneInfo
import re


def parse(data, code, now):
    if data["code"] != code:
        raise ValueError("Wrong instrument")
    stamps = []
    for side in ("bid", "ask"):
        dt = datetime.fromisoformat(data["svr_recv_time_" + side])
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=ZoneInfo("America/New_York"))
        stamps.append(dt.timestamp())
    if max(stamps) > now+2 or min(stamps) < now-15:
        raise ValueError("Stale or future timestamp")
    sides = []
    for key, direction in (("Bid",-1), ("Ask",1)):
        rows = []
        total = 0
        for price,qty,*_ in data[key]:
            p,q = Decimal(str(price)), Decimal(str(qty))
            if not (p.is_finite() and q.is_finite() and 0<p<10**9 and 0<q<10**12 and q==int(q)):
                raise ValueError("Invalid quote")
            if rows and direction*(p-rows[-1][0]) <= 0:
                raise ValueError("Unsorted book")
            total += int(q)
            rows.append((p,int(q),total))
        if len(rows)<2:
            raise ValueError("Insufficient depth")
        sides.append(rows)
    b,a = sides
    if b[0][0] > a[0][0]:
        raise ValueError("Crossed book")
    return min(stamps),b,a


def poll(api, code, out, stop):
    ctx = None
    try:
        ctx = api.OpenQuoteContext(host="127.0.0.1",port=11111)
        if ctx.subscribe([code],[api.SubType.ORDER_BOOK],subscribe_push=False)[0]!=api.RET_OK:
            out.put("Subscription denied or unavailable. Check OpenD and API permissions.")
            return
        while not stop.is_set():
            status,data = ctx.get_order_book(code,num=10)
            if status != api.RET_OK:
                out.put("Book unavailable. Check quote permissions.")
            else:
                try:
                    out.put(parse(data,code,time.time()))
                except (ValueError,KeyError,TypeError,ArithmeticError,OverflowError):
                    out.put("Depth hidden. Need fresh timestamps and two valid levels on both sides.")
            stop.wait(2)
    except Exception:
        out.put("Feed disconnected. Check local OpenD, then restart the viewer.")
    finally:
        if ctx is not None:
            ctx.close()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("ticker",nargs="?",default="AAPL")
    code=parser.parse_args().ticker.strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}",code):
        parser.error("Enter a US ticker such as AAPL")
    import tkinter as tk
    from tkinter import ttk
    import moomoo
    root=tk.Tk()
    root.title("QuantDesk | US depth")
    root.configure(bg="#101a28")
    def label(text,color,size):
        item=tk.Label(root,text=text,bg="#101a28",fg=color,font=("Segoe UI",size),wraplength=620)
        item.pack(padx=18,pady=8)
        return item
    label("QuantDesk   /   "+code+"   ·   Moomoo","#52e2bf",18)
    state=label("Connecting to local OpenD…","#f9cc81",11)
    grid=ttk.Treeview(root,columns=list("abcdef"),show="headings",height=10)
    for col,name in zip("abcdef",["Bid total","Shares","Bid USD","Ask USD","Shares","Ask total"]):
        grid.heading(col,text=name)
        grid.column(col,width=100,anchor="center")
    grid.pack(padx=18)
    label("Read only · up to 10 levels per side · refresh every 2 seconds\nProvider coverage only · imbalance uses displayed shares","#a1b3cb",10)
    stop=Event()
    out=Queue()
    Thread(target=poll,args=(moomoo,"US."+code,out,stop),daemon=True).start()
    last=None
    def draw():
        nonlocal last
        try:
            while True:
                last=out.get_nowait()
        except Empty:
            pass
        if last is not None:
            grid.delete(*grid.get_children())
            if isinstance(last,str):
                state.config(text=last)
            elif not -2<=time.time()-last[0]<=15:
                state.config(text="Stale feed · quotes hidden")
            else:
                stamp,b,a=last
                x,y=b[-1][2],a[-1][2]
                state.config(text=f"Spread ${a[0][0]-b[0][0]:.4f}   ·   Imbalance {(x-y)/(x+y):+.1%}   ·   Older side {max(0,time.time()-stamp):.1f}s ago")
                for i in range(max(len(b),len(a))):
                    left=b[i][::-1] if i<len(b) else ("",)*3
                    right=a[i] if i<len(a) else ("",)*3
                    grid.insert("","end",values=left+right)
        root.after(500,draw)
    draw()
    try:
        root.mainloop()
    finally:
        stop.set()


if __name__=="__main__":
    main()
