"""쉬는사이 로컬 서버. 실행은 python3 server.py."""
import argparse
import json
import math
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, unquote, urlencode, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent

# 인증 정보는 이 폴더의 .env 또는 실행 환경에서 읽는다.
if not os.getenv('VERCEL') and (ROOT / '.env').exists():
    for line in (ROOT / '.env').read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


class CacheError(Exception):
    pass


class TransitCache:
    """같은 목적지의 중복 조회를 막고 경로를 JSON에 저장한다."""

    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()

    def read(self):
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(data, dict):
                raise ValueError()
            return data
        except (OSError, ValueError) as error:
            raise CacheError() from error

    def get(self, key):
        with self.lock:
            return self.read().get(key)

    def set(self, key, value):
        with self.lock:
            data = self.read()
            data[key] = value
            temporary_path = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode='w', encoding='utf-8', dir=self.path.parent, delete=False
                ) as temporary:
                    temporary_path = Path(temporary.name)
                    json.dump(data, temporary, ensure_ascii=False)
                os.replace(temporary_path, self.path)
            except OSError as error:
                if temporary_path is not None:
                    temporary_path.unlink(missing_ok=True)
                raise CacheError() from error

    @contextmanager
    def claim(self, key):
        with self.lock:
            yield


CACHE_STORE = TransitCache(Path(tempfile.gettempdir()) / 'classbreak_transit_cache.json' if os.getenv('VERCEL') else ROOT / 'transit_cache.json')

CLIENT=os.getenv('NAVER_SEARCH_CLIENT_ID','');SECRET=os.getenv('NAVER_SEARCH_CLIENT_SECRET','')
MAP_CLIENT_ID=os.getenv('NAVER_MAP_CLIENT_ID','').strip()
TRANSIT_KEY=os.getenv('ODSAY_API_KEY','')
# ODsay Web 키는 등록한 URI와 Referer가 정확히 같아야 인증된다(포트·경로 포함 시 실패). Server 키(IP 등록)면 무시된다.
ODSAY_REFERER=os.getenv('ODSAY_REFERER','http://localhost')
CAMPUS=(37.48752,126.825799)
TERMS={'식사':'음식점','카페':'카페','공부':'도서관','산책':'공원','휴식':'공원','놀거리':'문화시설'}
SEARCH_RADIUS=4000 if TRANSIT_KEY else 1800

def distance_meters(lat,lng):
    rad=math.radians;dlat=rad(lat-CAMPUS[0]);dlng=rad(lng-CAMPUS[1])
    h=math.sin(dlat/2)**2+math.cos(rad(CAMPUS[0]))*math.cos(rad(lat))*math.sin(dlng/2)**2
    return 6371000*2*math.asin(math.sqrt(min(1,h)))

def naver_local(query):
    url='https://naverapihub.apigw.ntruss.com/search/v1/local?'+urlencode({'query':query,'display':5})
    req=Request(url,headers={'X-NCP-APIGW-API-KEY-ID':CLIENT,'X-NCP-APIGW-API-KEY':SECRET,'User-Agent':'ClassBreak/0.1'})
    with urlopen(req,timeout=12) as response:
        return json.load(response).get('items',[])

# ODsay는 초당 호출 수를 넘으면 429(Too Many Requests)를 준다. 서버 전체에서 한 번에 하나씩, 0.4초 간격으로 보내고 429면 잠시 후 재시도한다.
ODSAY_LOCK=threading.Lock();ODSAY_LAST=[0.0]
def odsay_error(data):
    err=data.get('error')
    if not err:return None
    err=err[0] if isinstance(err,list) and err else err
    if not isinstance(err,dict):return ('',str(err))
    return (str(err.get('code','')),err.get('msg') or err.get('message') or '')
def odsay_get(url):
    for attempt in range(3):
        with ODSAY_LOCK:
            wait=ODSAY_LAST[0]+0.4-time.time()
            if wait>0:time.sleep(wait)
            try:
                with urlopen(Request(url,headers={'User-Agent':'ClassBreak/0.1','Referer':ODSAY_REFERER}),timeout=12) as r:data=json.load(r)
            except HTTPError as e:
                if e.code!=429:raise
                data={'error':{'code':'429','msg':'Too Many Requests'}}
            finally:ODSAY_LAST[0]=time.time()
        err=odsay_error(data)
        if err and (err[0]=='429' or 'Too Many' in err[1]):time.sleep(1.5*(attempt+1));continue
        return data
    return data
def transit_path(start,end):
    query={'apiKey':TRANSIT_KEY,'SX':start[0],'SY':start[1],'EX':end[0],'EY':end[1],'OPT':0,'SearchType':0,'SearchPathType':0}
    data=odsay_get('https://api.odsay.com/v1/api/searchPubTransPathT?'+urlencode(query))
    # ODsay는 오류도 HTTP 200으로 보내고 error에 담는다(객체 또는 배열). 인증·한도 오류를 '경로 없음'으로 오해하지 않도록 구분한다.
    err=odsay_error(data)
    if err:
        code,msg=err
        if code in ('-98','-99','3','4','5','6'):raise ValueError('이 구간의 대중교통 경로를 찾지 못했습니다.')
        raise RuntimeError(f'ODsay 오류({code}) {msg}'.strip())
    paths=data.get('result',{}).get('path',[])
    paths=[p for p in paths if p.get('pathType') in [1,2,3] and isinstance(p.get('info',{}).get('totalTime'),(float,int)) and p['info']['totalTime']>0]
    if not paths:raise ValueError('이 구간의 대중교통 경로를 찾지 못했습니다.')
    path=min(paths,key=lambda p:p['info']['totalTime']);segments=[]
    for sub in path.get('subPath',[]):
        kind=sub.get('trafficType');lanes=sub.get('lane',[])
        label='도보' if kind==3 else ('버스 '+str(lanes[0].get('busNo','')) if kind==2 and lanes else lanes[0].get('name','지하철') if kind==1 and lanes else '대중교통')
        segments.append({'label':label,'minutes':sub.get('sectionTime',0),'from':sub.get('startName',''),'to':sub.get('endName','')})
    return {'minutes':math.ceil(path['info']['totalTime']),'segments':segments}


def reply(status,data):return status,data

def dispatch(path,args):
    if path=='/api/config':return reply(200,{'naverMapClientId':MAP_CLIENT_ID,'naverSearch':bool(CLIENT and SECRET),'transit':bool(TRANSIT_KEY),'radius':SEARCH_RADIUS})
    if path=='/api/transit':
        if not TRANSIT_KEY:return reply(503,{'error':'대중교통 API 키 설정 후 서버를 다시 실행하세요.'})
        try:
            lng=float(args.get('lng',[''])[0]);lat=float(args.get('lat',[''])[0])
            if not (math.isfinite(lat) and math.isfinite(lng) and -90<=lat<=90 and -180<=lng<=180) or distance_meters(lat,lng)>SEARCH_RADIUS+300:raise ValueError()
        except (ValueError,TypeError):return reply(400,{'error':'학교 주변 목적지만 조회할 수 있습니다.'})
        key=f'{lng:.6f},{lat:.6f}'
        try:
            cached=CACHE_STORE.get(key)
            if cached is not None:return reply(200,cached)
            with CACHE_STORE.claim(key):
                cached=CACHE_STORE.get(key)
                if cached is not None:return reply(200,cached)
                # 저장된 경로를 다시 확인한 뒤 새 목적지만 API로 조회한다.
                go=transit_path((126.825799,37.48752),(lng,lat))
                back={'minutes':go['minutes'],'segments':[{**s,'from':s['to'],'to':s['from']} for s in reversed(go['segments'])],'assumed':True}
                result={'outbound':go,'inbound':back,'minutes':go['minutes']*2,'waitBuffer':10}
                CACHE_STORE.set(key,result)
                return reply(200,result)
        except CacheError:return reply(503,{'error':'경로 저장소에 연결하지 못해 추가 조회를 중단했습니다. 잠시 후 다시 시도하세요.'})
        except ValueError as e:return reply(404,{'error':str(e)})
        except RuntimeError as e:return reply(502,{'error':str(e)+' · ODsay 키 설정과 호출 한도를 확인하세요.'})
        except Exception:return reply(502,{'error':'대중교통 경로 조회 실패. 잠시 후 다시 시도하세요.'})
    if path=='/api/places':
        activity=args.get('activity',[''])[0]
        if activity not in TERMS:return reply(400,{'error':'활동을 확인하세요.'})
        if not CLIENT or not SECRET:return reply(503,{'error':'네이버 검색 API 키 설정 후 서버를 다시 실행하세요.'})
        query='성공회대 '+TERMS[activity]
        try:
            return reply(200,{'query':query,'items':naver_local(query)})
        except HTTPError as error:
            return reply(502,{'error':f'네이버 지역 검색 요청에 실패했습니다 ({error.code}).'})
        except (OSError, ValueError):
            return reply(502,{'error':'네이버 지역 검색 응답을 가져오지 못했습니다.'})
    return reply(404,{'error':'없는 API 경로입니다.'})


def send_api_response(handler, path, args):
    status, data = dispatch(path, args)
    body = json.dumps(data, ensure_ascii=False).encode()
    handler.send_response(status)
    handler.send_header('Content-Type', 'application/json; charset=utf-8')
    handler.send_header('Cache-Control', 'no-store')
    handler.send_header('Content-Length', str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
    def do_GET(self):
        u=urlparse(self.path)
        if u.path.startswith('/api/'):
            send_api_response(self, u.path, parse_qs(u.query))
            return
        if unquote(u.path) not in ['/','/index.html','/장소데이터.json']:
            self.send_error(404);return
        super().do_GET()
    def do_HEAD(self):
        if urlparse(self.path).path not in ['/','/index.html']:self.send_error(404);return
        super().do_HEAD()
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8000);args=parser.parse_args()
    print(f'쉬는사이 http://localhost:{args.port}',flush=True)
    ThreadingHTTPServer(('127.0.0.1',args.port),Handler).serve_forever()
