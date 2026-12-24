"""Original Access user JWT verification using PyJWT, no local auth bypass."""
from dataclasses import dataclass
import re
from threading import Lock
from time import monotonic

import httpx
import jwt
from .common import APIError,digest,require


@dataclass(frozen=True)
class AccessConfig:
    issuer:str
    audience:str
    emails:tuple[str,...]
    app_origin:str

    def validate(self):
        require(bool(re.fullmatch(r'https://[a-z0-9-]+\.cloudflareaccess\.com',self.issuer)),500,'auth_config_invalid')
        require(bool(self.audience.strip()) and len(self.audience)<=1000,500,'auth_config_invalid')
        require(1<=len(self.emails)<=2 and len(set(self.emails))==len(self.emails)
                and all(e==e.strip().lower() and re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',e) for e in self.emails),500,'auth_config_invalid')
        from urllib.parse import urlsplit
        url=urlsplit(self.app_origin)
        require(url.scheme=='https' and bool(url.netloc) and not url.username and not url.password
                and not url.path and not url.query and not url.fragment,500,'auth_config_invalid')


class AccessVerifier:
    def __init__(self,config,fetch_keys=None):
        config.validate();self.config=config;self.fetch_keys=fetch_keys or self._fetch
        self.lock=Lock();self.keys=[];self.expires=0;self.last_fetch=-float('inf')

    def _fetch(self):
        with httpx.Client(timeout=5,follow_redirects=False,trust_env=False) as client:
            response=client.get(self.config.issuer+'/cdn-cgi/access/certs',headers={'Accept':'application/json'})
            if response.status_code!=200 or len(response.content)>128*1024:raise ValueError('keys unavailable')
            return response.json()['keys']

    def verify(self,header):
        try:
            if not isinstance(header,str) or not header.startswith('Bearer '):raise ValueError('token missing')
            token=header[7:]
            if not 1<=len(token)<=16000:raise ValueError('token size')
            info=jwt.get_unverified_header(token)
            if info.get('alg')!='RS256' or not isinstance(info.get('kid'),str) or not info['kid']:raise ValueError('header')
            with self.lock:
                if monotonic()>=self.expires or not any(k.get('kid')==info['kid'] for k in self.keys):
                    if monotonic()-self.last_fetch<5:raise ValueError('key refresh cooldown')
                    self.last_fetch=monotonic()
                    keys=self.fetch_keys()
                    if not isinstance(keys,list) or len(keys)>100:raise ValueError('keys')
                    self.keys=keys;self.expires=monotonic()+300
                matches=[k for k in self.keys if k.get('kid')==info['kid']]
                if len(matches)!=1:raise ValueError('key identity')
                key=matches[0]
                if key.get('kty')!='RSA' or key.get('alg') not in (None,'RS256') or key.get('use') not in (None,'sig'):raise ValueError('key type')
                public=jwt.PyJWK.from_dict(key,algorithm='RS256').key
            claims=jwt.decode(token,public,algorithms=['RS256'],audience=self.config.audience,issuer=self.config.issuer,
                              options={'require':['iss','aud','exp','iat','sub','email']})
            if not isinstance(claims['aud'],list) or self.config.audience not in claims['aud']:raise ValueError('audience')
            if not isinstance(claims['sub'],str) or not 1<=len(claims['sub'])<=500:raise ValueError('subject')
            email=claims['email']
            if not isinstance(email,str) or email.lower() not in self.config.emails:raise ValueError('member')
            if any(type(claims[k]) is not int for k in ('exp','iat')) or ('nbf' in claims and type(claims['nbf']) is not int):raise ValueError('time')
            return digest({'iss':claims['iss'],'sub':claims['sub']})
        except Exception:
            raise APIError(401,'authentication_required') from None
