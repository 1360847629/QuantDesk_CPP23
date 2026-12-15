"""Adapter loaded by Pyodide. Calculator functions are appended at build time."""
import json, math, statistics, time, io, csv
import statistics as st
from datetime import datetime, timezone
from types import SimpleNamespace
import js

dataset=json.loads(market_json)
DAY=86400

def native(mode,*args,samples=''):
    reply=json.loads(js.nativePricing(mode,*args,*([0]*(7-len(args))),samples))
    if 'error' in reply:
        raise ValueError(reply['error'])
    return reply

def risk(losses,confidence):
    response=native(2,confidence,samples=' '.join(map(str,losses)))
    return response['var'],response['es']

qd=SimpleNamespace(fixed=lambda *a:native(0,*a),european=lambda *a:native(1,*a),risk=risk)

def candles(product,cutoff):
    return {int(k):v for k,v in dataset['bars'][product].items() if int(k)<cutoff}

def treasury(year):
    if str(year) not in dataset['years']:
        raise ValueError('Available years: '+', '.join(sorted(dataset['years'])))
    return [dataset['years'][str(year)]]

def respond(raw):
    data=json.loads(raw)
    if data['mode']=='BTC':
        return json.dumps(dataset['ticker'])
    return json.dumps(calculate(data),allow_nan=False)

def export_excel(req):
    import xlsxwriter
    out=req['export']
    with xlsxwriter.Workbook('/tmp/desk.xlsx',{'in_memory':True,'strings_to_urls':False,
                                                'strings_to_formulas':False}) as wb:
        head=wb.add_format({'bold':True,'bg_color':'#133442','font_color':'#FFFFFF'})
        num=wb.add_format({'num_format':'#,##0.000000'})
        def sheet(name,labels):
            ws=wb.add_worksheet(name)
            ws.freeze_panes(1,1)
            ws.set_column(0,len(labels)-1,20)
            ws.write_row(0,0,labels,head)
            return ws
        ws=sheet('Summary',['QuantDesk',out['mode']])
        ws.set_column(0,0,29)
        ws.set_column(1,1,85)
        ws.write_row(1,0,['Data source',out['source']])
        ws.write_row(2,0,['Exported UTC',datetime.now(timezone.utc).isoformat()])
        ws.write_row(4,0,['Metric','Value'],head)
        for i,(name,n) in enumerate(out['metrics'].items(),5):
            ws.write_string(i,0,name)
            ws.write_number(i,1,n,num)
        params=sheet('Inputs',['Parameter','Value'])
        params.set_column(0,0,36)
        params.set_column(1,1,65)
        i=1
        for name,value in zip(req['labels'],out['inputs']):
            for j,part in enumerate(str(value).split(','),1):
                params.write_string(i,0,name if ',' not in str(value) else f'{name} [{j}]')
                params.write_number(i,1,float(part))
                i+=1
        ws=sheet('Series',['Observation',out['axis']])
        ws.set_column(1,1,55)
        for i,n in enumerate(out['line']):
            ws.write_row(i+1,0,[i,n])
        if 'ledger' in out:
            ledger=sheet('Daily replay',['UTC date','BTC open','BTC close','ETH open','ETH close',
                                        'Prior z','BTC side','Gross USD','Cost USD','Equity USD'])
            for i,row in enumerate(out['ledger'],1):
                ledger.write_row(i,0,row)
