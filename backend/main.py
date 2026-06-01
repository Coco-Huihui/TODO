from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from peewee import *
from typing import Optional
import bcrypt
import jwt
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import uvicorn


class PasswordUtil:
    @staticmethod
    def encrypt(plain_password: str) -> str:
        return bcrypt.hashpw(plain_password.encode(), bcrypt.gensalt()).decode()

    @staticmethod
    def decrypt(plain_password: str, hashed_password: str) -> bool:
        try:
            return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())
        except ValueError:
            return False

class JwtUtils:
    SECRET_KEY = "your-secret-key-change-this-in-production"
    ALGORITHM = "HS256"
    EXPIRE_MINUTES = 60 * 24  

    _bearer = HTTPBearer()

    @staticmethod
    def create_token(user_id: int, username: str, expires_delta: Optional[timedelta] = None) -> str:
        if expires_delta is None:
            expires_delta = timedelta(minutes=JwtUtils.EXPIRE_MINUTES)
        expire = datetime.utcnow() + expires_delta
        payload = {
            "sub": str(user_id),
            "username": username,
            "exp": expire,
            "iat": datetime.utcnow(),
        }
        return jwt.encode(payload, JwtUtils.SECRET_KEY, algorithm=JwtUtils.ALGORITHM)

    @staticmethod
    def decode_token(token: str) -> dict:
        try:
            payload = jwt.decode(token, JwtUtils.SECRET_KEY, algorithms=[JwtUtils.ALGORITHM])
            return payload
        except jwt.ExpiredSignatureError:
            raise BusinessException(
                code=401,
                msg="Token 已过旧",
                status_code=401,
            )
        except jwt.InvalidTokenError:
            raise BusinessException(
                code=401,
                msg="无效的 Token",
                status_code=401,
            )

    @staticmethod
    async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(_bearer)) -> dict:
        token = credentials.credentials
        payload = JwtUtils.decode_token(token)
        return payload

db = MySQLDatabase(
    'todo',
    user='root',
    password='kissme',  
    host='localhost',
    port=3306
)

class User(Model):
    username = CharField(unique=True)
    password = CharField()

    class Meta:
        database = db

class Todo(Model):
    title = CharField()
    user_id = IntegerField()

    class Meta:
        database = db

def init_db() -> None:
    if db.deferred:
        db.init(
            'todo',
            user='root',
            password='kissme',
            host='localhost',
            port=3306,
        )
    if db.is_closed():
        db.connect(reuse_if_open=True)
    with db.connection_context():
        db.create_tables([User, Todo], safe=True)


def close_db() -> None:
    if not db.is_closed():
        db.close()


async def get_current_user_depends(credentials: HTTPAuthorizationCredentials = Depends(JwtUtils._bearer)) -> User:
    try:
        payload = JwtUtils.decode_token(credentials.credentials)
        user_id = int(payload.get("sub"))
        user = User.get_or_none(User.id == user_id)
        if not user:
            raise BusinessException(code=401, msg="用户不存在", status_code=401)
        return user
    except BusinessException:
        raise
    except Exception as e:
        raise BusinessException(code=401, msg=f"验证失败: {str(e)}", status_code=401)

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield
    close_db()

app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class QuickResponse:
    @staticmethod
    def success(data=None, msg="成功", code=200):
        return {"code": code, "msg": msg, "data": data}

    @staticmethod
    def error(msg="失败", code=400):
        return {"code": code, "msg": msg}
    
class BusinessException(Exception):
    def __init__(self, code: int = 400, msg: str = "业务异常", status_code: int = 400):
        super().__init__()
        self.code = code
        self.msg = msg
        self.status_code = status_code

@app.exception_handler(BusinessException)
def handle_business_exception(request: Request, exc: BusinessException):
    return JSONResponse(status_code=exc.status_code, content=QuickResponse.error(msg=exc.msg, code=exc.code))

@app.exception_handler(HTTPException)
def handle_http_exception(request: Request, exc: HTTPException):
    msg = exc.detail if isinstance(exc.detail, str) else "请求错误"
    return JSONResponse(status_code=exc.status_code, content=QuickResponse.error(msg=msg, code=exc.status_code))

@app.exception_handler(Exception)
def handle_generic_exception(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content=QuickResponse.error(msg="内部服务器错误", code=500))


@app.post("/register")
def register(username: str, password: str):
    try:
        if User.get_or_none(User.username == username):
            raise BusinessException(code=400, msg="用户名已存在")
        hashed_pwd = PasswordUtil.encrypt(password)
        User.create(username=username, password=hashed_pwd)
        return QuickResponse.success(msg="注册成功")
    except BusinessException:
        raise
    except Exception as e:
        raise BusinessException(code=500, msg=f"注册失败: {str(e)}", status_code=500)

@app.post("/login")
def login(username: str, password: str):
    try:
        user = User.get_or_none(User.username == username)
        if not user or not PasswordUtil.decrypt(password, user.password):
            raise BusinessException(code=400, msg="账号或密码错误")
        token = JwtUtils.create_token(user.id, user.username)
        return QuickResponse.success(data={"token": token}, msg="登录成功")
    except BusinessException:
        raise
    except Exception as e:
        raise BusinessException(code=500, msg=f"登录失败: {str(e)}", status_code=500)

@app.post("/change-password")
def change_password(old_password: str, new_password: str, user: User = Depends(get_current_user_depends)):
    try:
        if not PasswordUtil.decrypt(old_password, user.password):
            raise BusinessException(code=400, msg="旧密码错误")
        user.password = PasswordUtil.encrypt(new_password)
        user.save()
        return QuickResponse.success(msg="密码修改成功，请重新登录")
    except BusinessException:
        raise
    except Exception as e:
        raise BusinessException(code=500, msg=f"修改密码失败: {str(e)}", status_code=500)

@app.delete("/delete-user")
def delete_user(password: str, user: User = Depends(get_current_user_depends)):
    try:
        if not PasswordUtil.decrypt(password, user.password):
            raise BusinessException(code=400, msg="密码错误，无法注销")
        Todo.delete().where(Todo.user_id == user.id).execute()
        user.delete_instance()
        return QuickResponse.success(msg="账号已注销，数据已清空")
    except BusinessException:
        raise
    except Exception as e:
        raise BusinessException(code=500, msg=f"注销失败: {str(e)}", status_code=500)

@app.get("/todo")
def get_todo(user: User = Depends(get_current_user_depends)):
    try:
        todos = list(Todo.select().where(Todo.user_id == user.id).dicts())
        return QuickResponse.success(data=todos, msg="获取成功")
    except Exception as e:
        raise BusinessException(code=500, msg=f"获取待办失败: {str(e)}", status_code=500)

@app.post("/todo")
def add_todo(title: str, user: User = Depends(get_current_user_depends)):
    try:
        Todo.create(title=title, user_id=user.id)
        return QuickResponse.success(msg="添加成功")
    except Exception as e:
        raise BusinessException(code=500, msg=f"添加待办失败: {str(e)}", status_code=500)

@app.delete("/todo/{todo_id}")
def delete_todo(todo_id: int, user: User = Depends(get_current_user_depends)):
    try:
        Todo.delete().where(Todo.id == todo_id, Todo.user_id == user.id).execute()
        return QuickResponse.success(msg="删除成功")
    except Exception as e:
        raise BusinessException(code=500, msg=f"删除待办失败: {str(e)}", status_code=500)

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)