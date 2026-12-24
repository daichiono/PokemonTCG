"""Authenticated JSON API; no dashboard, auth policy, training or cloud creation."""
import json
import re
from time import monotonic

from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse
from .common import APIError,require,unique
from .service import PlayService,ALLOWED_AI

ID=re.compile(r'[a-f0-9]{32}\Z')


def create_app(store,verifier,*,catalog=None,seed_factory=None):
    service=PlayService(store,catalog,seed_factory)
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    app.state.play=service

    @app.exception_handler(APIError)
    async def expected_error(request,error):
        return JSONResponse({'error':error.code},status_code=error.status,headers={'Cache-Control':'private, no-store'})

    @app.middleware('http')
    async def boundary(request,call_next):
        started=monotonic();lease=None
        budget=getattr(store,'budget',None)
        try:
            if request.url.path=='/healthz' and request.method=='GET':return JSONResponse({'status':'ok'})
            if budget is not None:lease=budget.admit_request()
            request.state.owner=verifier.verify(request.headers.get('authorization'))
            origin=request.headers.get('origin')
            require(origin in (None,verifier.config.app_origin),403,'origin_not_allowed')
            require(request.headers.get('sec-fetch-site') not in ('cross-site',),403,'cross_site_not_allowed')
            if request.method not in ('GET','HEAD'):
                require(request.headers.get('content-type','').split(';')[0].strip().lower()=='application/json',415,'JSON_required')
                size=0;parts=[]
                async for part in request.stream():
                    size+=len(part);require(size<=8192,413,'request_too_large');parts.append(part)
                try:request.state.body=json.loads(b''.join(parts),object_pairs_hook=unique,parse_constant=lambda v:(_ for _ in ()).throw(ValueError()))
                except (ValueError,UnicodeDecodeError):raise APIError(422,'invalid_JSON') from None
            response=await call_next(request)
        except APIError as error:response=JSONResponse({'error':error.code},status_code=error.status)
        except Exception:response=JSONResponse({'error':'service_unavailable'},status_code=503)
        if lease is not None:
            try:budget.settle_request(lease,(monotonic()-started)*1000)
            except Exception:pass # Full reservation retained; never retry/refund blindly.
        response.headers['Cache-Control']='private, no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        return response

    def body(request,keys):
        value=request.state.body
        require(isinstance(value,dict) and set(value)==set(keys),422,'invalid_fields')
        require(isinstance(value.get('request_id'),str) and bool(ID.fullmatch(value['request_id'])),422,'invalid_request_id')
        return value

    def game_id(value):
        require(bool(ID.fullmatch(value)),404,'game_not_found');return value

    def revision(value):require(type(value) is int and 0<=value<=10000,422,'invalid_revision')

    @app.get('/api/play/v1/catalog')
    def catalog_route(request:Request):return service.catalog_document()

    @app.post('/api/play/v1/games')
    def create_route(request:Request):
        value=body(request,('request_id','own_version','opponent_version','ai','first','capture','capture_consent'))
        require(all(isinstance(value[k],str) and 1<=len(value[k])<=200 for k in ('own_version','opponent_version','ai')),422,'invalid_selection')
        require(type(value['first']) is int and value['first'] in (0,1),422,'invalid_first')
        require(type(value['capture']) is bool and type(value['capture_consent']) is bool,422,'invalid_consent')
        require(value['ai'] in ALLOWED_AI,422,'AI_not_allowed')
        try:return service.create(request.state.owner,value)
        except ValueError:raise APIError(422,'invalid_recipe') from None

    @app.get('/api/play/v1/games/{identifier}')
    def get_route(identifier:str,request:Request):return service.get(request.state.owner,game_id(identifier))

    @app.get('/api/play/v1/games/{identifier}/actions')
    def actions_route(identifier:str,request:Request,revision:int,offset:int=0,limit:int=50):
        require(0<=revision<=10000 and 0<=offset<=10000000 and 1<=limit<=100,422,'invalid_page')
        return service.actions(request.state.owner,game_id(identifier),revision,offset,limit)

    @app.post('/api/play/v1/games/{identifier}/actions')
    def move_route(identifier:str,request:Request):
        value=body(request,('request_id','revision','action_id'));revision(value['revision'])
        require(isinstance(value['action_id'],str) and bool(re.fullmatch('[a-f0-9]{64}',value['action_id'])),422,'invalid_action_id')
        return service.move(request.state.owner,game_id(identifier),value)

    @app.post('/api/play/v1/games/{identifier}/advance')
    def advance_route(identifier:str,request:Request):
        value=body(request,('request_id','revision'));revision(value['revision'])
        return service.move(request.state.owner,game_id(identifier),value,AI=True)

    @app.post('/api/play/v1/games/{identifier}/capture/revoke')
    def revoke_route(identifier:str,request:Request):
        value=body(request,('request_id','revision'));revision(value['revision'])
        return service.revoke(request.state.owner,game_id(identifier),value)

    return app
