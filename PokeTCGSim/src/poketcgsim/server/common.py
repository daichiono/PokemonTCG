from hashlib import sha256
import json


class APIError(Exception):
    def __init__(self,status,code):
        self.status,self.code=status,code
        super().__init__(code)


def encoded(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)


def digest(value):
    return sha256(encoded(value).encode()).hexdigest()


def require(condition,status,code):
    if not condition:raise APIError(status,code)


def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate JSON member')
        result[key]=value
    return result
