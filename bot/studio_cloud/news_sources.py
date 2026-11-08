"""Bounded, cached news search. Counts news items, never invents audience metrics."""
import concurrent.futures,datetime,html,json,threading,time,urllib.request,urllib.parse,xml.etree.ElementTree as ET
CACHE={};LOCK=threading.Lock()
REGIONS=[('США','US','en-US','US:en'),('Китай','CN','zh-CN','CN:zh-Hans'),('Европа','GB','en-GB','GB:en'),('Россия','RU','ru','RU:ru')]
def collect(topic):
    topic=str(topic).strip()[:100] or 'artificial intelligence'
    with LOCK:
        old=CACHE.get(topic)
        if old and time.time()-old[0]<120:return old[1]
    def fetch(region):
        name,gl,hl,ceid=region
        url='https://news.google.com/rss/search?'+urllib.parse.urlencode({'q':topic+' when:1d','hl':hl,'gl':gl,'ceid':ceid})
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'OrsofeyStudio/1.0'}),timeout=12) as r:raw=r.read(2_000_001)
            if len(raw)>2_000_000 or b'<!DOCTYPE' in raw:raise ValueError()
            items=[]
            for item in ET.fromstring(raw).findall('./channel/item')[:35]:
                link=item.findtext('link','')
                if urllib.parse.urlsplit(link).scheme in ('https','http'):
                    items.append({'title':item.findtext('title',''),'url':link,'date':item.findtext('pubDate',''),'source':item.findtext('source','')})
            return {'region':name,'items':items,'error':''}
        except Exception:return {'region':name,'items':[],'error':'Источник временно недоступен'}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:regions=list(pool.map(fetch,REGIONS))
    result={'topic':topic,'checked':datetime.datetime.now(datetime.timezone.utc).isoformat(),'regions':regions,'interval':120,
            'notice':'Регион — выпуск новостного агрегатора, а не подтверждённая страна события. Число публикаций не равно просмотрам или популярности роликов.'}
    with LOCK:
        if len(CACHE)>=32:CACHE.clear()
        CACHE[topic]=(time.time(),result)
    return result

