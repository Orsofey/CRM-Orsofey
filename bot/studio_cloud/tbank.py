"""T-Bank EACQ: signed requests and server-verified one-time 30-day payments.

No recurring charges or card details are collected by this application.
"""
import hashlib
import hmac
import os
import re
from decimal import Decimal
import aiohttp


def token(data, password):
    values={k:v for k,v in data.items() if k!='Token' and v is not None and not isinstance(v,(dict,list))}
    values['Password']=password
    def scalar(v):return str(v).lower() if isinstance(v,bool) else str(v)
    return hashlib.sha256(''.join(scalar(values[k]) for k in sorted(values)).encode()).hexdigest()


def ready():
    required=('TBANK_TERMINAL_KEY','TBANK_PASSWORD','STUDIO_PRICE_RUB','STUDIO_TAXATION','STUDIO_TAX','STUDIO_TERMS_URL')
    mode=os.environ.get('STUDIO_BILLING_MODE','test')
    terminal=os.environ.get('TBANK_TERMINAL_KEY','')
    return (os.environ.get('STUDIO_CHECKOUT_ENABLED')=='1' and all(os.environ.get(k) for k in required)
            and bool(re.fullmatch(r'[1-9]\d{0,5}\.\d{2}',os.environ.get('STUDIO_PRICE_RUB','')))
            and mode in ('test','live') and terminal.endswith('DEMO')==(mode=='test'))


def verify_notice(data):
    return (ready() and data.get('TerminalKey')==os.environ['TBANK_TERMINAL_KEY']
            and hmac.compare_digest(str(data.get('Token','')),token(data,os.environ['TBANK_PASSWORD'])))


async def request(method, data):
    if not ready():raise ValueError('Т-Банк ещё не настроен владельцем.')
    data={**data,'TerminalKey':os.environ['TBANK_TERMINAL_KEY']}
    data['Token']=token(data,os.environ['TBANK_PASSWORD'])
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
        async with session.post('https://securepay.tinkoff.ru/v2/'+method,json=data,allow_redirects=False) as r:
            if r.status!=200:raise ValueError('Т-Банк временно недоступен.')
            result=await r.json()
    if result.get('Success') is not True or result.get('TerminalKey')!=data['TerminalKey']:
        raise ValueError('Т-Банк отклонил запрос. Проверь настройки терминала.')
    return result


async def checkout(order, amount, email, origin):
    kopecks=int(Decimal(amount)*100)
    result=await request('Init',{'Amount':kopecks,'OrderId':order,
        'Description':'Orsofey Studio — доступ на 30 дней',
        'NotificationURL':origin+'/studio/api/billing/webhook',
        'SuccessURL':origin+'/studio/?payment='+order,'FailURL':origin+'/studio/?payment='+order,
        'Receipt':{'Email':email,'Taxation':os.environ['STUDIO_TAXATION'],
          'Items':[{'Name':'Orsofey Studio — 30 дней','Price':kopecks,'Quantity':1,'Amount':kopecks,
                    'Tax':os.environ['STUDIO_TAX'],'PaymentMethod':'full_payment','PaymentObject':'service'}]}})
    if result.get('OrderId')!=order or result.get('Amount')!=kopecks:raise ValueError('Ответ банка не соответствует заказу.')
    from urllib.parse import urlsplit
    url=str(result.get('PaymentURL',''));host=urlsplit(url)
    if host.scheme!='https' or host.hostname not in ('securepay.tinkoff.ru','pay.tbank.ru','rest-api-test.tinkoff.ru'):
        raise ValueError('Банк вернул неизвестный адрес оплаты.')
    return str(result['PaymentId']),url


async def payment(payment_id):
    data=await request('GetState',{'PaymentId':str(payment_id)})
    if str(data.get('PaymentId'))!=str(payment_id):raise ValueError('Не совпадает номер платежа.')
    # Normalize only a verified bank response into the store's narrow settlement contract.
    return {'id':str(data['PaymentId']),'metadata':{'order':str(data.get('OrderId',''))},
            'amount':{'value':f"{Decimal(data['Amount'])/100:.2f}",'currency':'RUB'},
            'status':'succeeded' if data.get('Status')=='CONFIRMED' else 'pending',
            'paid':data.get('Status')=='CONFIRMED'}
