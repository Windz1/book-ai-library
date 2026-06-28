import hashlib
import json
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session, joinedload
from starlette.middleware.sessions import SessionMiddleware

from ai_service import chat_with_library, recommend_books_by_history, recommend_books_by_interest
from database import Base, SessionLocal, engine, get_db
from models import AIRecommendRecord, Book, BorrowRecord, User


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def hash_password(password: str) -> str:
    """使用 PBKDF2 保存密码，避免明文入库。"""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, expected = stored.split("$", 1)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000)
        return secrets.compare_digest(digest.hex(), expected)
    except ValueError:
        return False


def seed_database() -> None:
    Base.metadata.create_all(bind=engine)
    # 兼容已经运行过的旧数据库，自动补充详情字段。
    with engine.begin() as connection:
        existing = {
            row[1] for row in connection.execute(text("PRAGMA table_info(books)")).fetchall()
        }
        additions = {
            "highlights": "TEXT NOT NULL DEFAULT ''",
            "suitable_for": "TEXT NOT NULL DEFAULT ''",
            "learning_advice": "TEXT NOT NULL DEFAULT ''",
            "difficulty": "VARCHAR(30) NOT NULL DEFAULT '入门'",
        }
        for column, definition in additions.items():
            if column not in existing:
                connection.execute(text(f"ALTER TABLE books ADD COLUMN {column} {definition}"))

    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            db.add_all(
                [
                    User(username="admin", password=hash_password("admin123"), role="admin"),
                    User(username="student1", password=hash_password("123456"), role="user"),
                    User(username="student2", password=hash_password("123456"), role="user"),
                ]
            )

        books = [
            ("Python 编程基础", "李明", "软件开发", "清华大学出版社", "从变量、流程控制到函数和面向对象，配有校园场景编程案例。", "语法循序渐进；案例贴近学生生活；每章配套练习。", "Python 零基础学生、人工智能专业新生", "先完成语法练习，再独立实现一个通讯录或成绩管理项目。", "入门", 5, 18),
            ("机器学习实战", "周志华", "人工智能", "人民邮电出版社", "通过分类、回归、聚类等项目理解机器学习核心方法。", "算法原理与代码并重；真实数据集；覆盖模型评估。", "掌握 Python、希望进入机器学习方向的学生", "先补充 NumPy 和概率基础，再逐章复现案例并比较模型效果。", "进阶", 4, 26),
            ("深度学习入门", "斋藤康毅", "人工智能", "人民邮电出版社", "以 Python 实现神经网络，理解反向传播、卷积网络和训练过程。", "从零实现神经网络；图示清晰；弱化复杂公式。", "有 Python 基础的 AI 初学者", "手写核心网络后，再使用 PyTorch 重做同一任务。", "进阶", 3, 22),
            ("人工智能导论", "王万森", "人工智能", "高等教育出版社", "系统介绍搜索、知识表示、机器学习与智能系统应用。", "知识体系完整；覆盖经典 AI；适合课程复习。", "人工智能及计算机相关专业学生", "配合课程进度制作知识地图，重点理解不同方法的适用场景。", "入门", 6, 31),
            ("数据库系统概论", "王珊", "数据库", "高等教育出版社", "涵盖关系数据库、SQL、数据库设计、事务与系统安全。", "理论体系规范；SQL 内容完整；适合考试与项目。", "软件开发、数据管理方向学生", "边学 SQL 边设计一个校园业务数据库，并练习规范化。", "进阶", 5, 16),
            ("计算机网络基础", "谢希仁", "网络技术", "电子工业出版社", "从体系结构到 TCP/IP，解释数据如何在互联网中传输。", "协议分层清晰；案例丰富；适合建立网络全局观。", "计算机专业学生和网络运维入门者", "使用 Wireshark 观察真实报文，把协议概念与网络现象对应起来。", "入门", 4, 12),
            ("Web 前端开发实战", "陈强", "软件开发", "机械工业出版社", "使用 HTML、CSS 和 JavaScript 完成响应式网页项目。", "项目驱动；覆盖响应式布局；强调浏览器交互。", "前端开发零基础学生", "每章都制作可展示页面，最终整合为个人作品集网站。", "入门", 5, 20),
            ("FastAPI 项目开发", "刘洋", "软件开发", "电子工业出版社", "从路由、模板、数据库到部署，完成 Python Web 项目。", "覆盖完整后端流程；接口文档自动化；适合课程项目。", "掌握 Python 基础、想开发 Web 后端的学生", "结合本系统代码阅读，新增一个业务功能并编写接口测试。", "进阶", 3, 15),
            ("软件测试技术", "张华", "软件开发", "清华大学出版社", "讲解测试设计、自动化测试和软件质量保障流程。", "覆盖黑盒与白盒；包含自动化案例；强调测试思维。", "软件开发、测试及质量保障方向学生", "为自己的课程项目编写测试计划、边界用例和自动化脚本。", "入门", 4, 9),
            ("数据结构与算法", "严蔚敏", "计算机基础", "清华大学出版社", "介绍线性表、树、图、排序及经典算法分析方法。", "经典教材；结构严谨；覆盖常见考试与面试题型。", "需要夯实编程基础的计算机专业学生", "按数据结构分类刷题，记录时间复杂度和常见解题模板。", "进阶", 6, 28),
            ("Linux 操作系统基础", "赵磊", "计算机基础", "人民邮电出版社", "覆盖 Linux 命令、权限、进程、网络与服务器基础。", "命令示例丰富；贴近服务器环境；可边学边练。", "后端开发、运维和网络方向学生", "安装虚拟机，每天使用命令行完成文件、用户和服务管理任务。", "入门", 4, 11),
            ("大学生职业规划", "孙晓梅", "职业规划", "高等教育出版社", "帮助学生认识专业方向、制定学习计划与求职目标。", "包含能力测评；行业分析；提供行动计划模板。", "希望明确学习和就业方向的大学生", "结合目标岗位建立能力清单，每月检查作品、证书和实践进度。", "入门", 7, 8),
            ("PyTorch 深度学习实战", "陈云", "人工智能", "电子工业出版社", "使用 PyTorch 完成图像分类、文本分析与模型训练项目。", "工程实践丰富；覆盖训练调优；提供完整项目流程。", "完成深度学习入门、希望提升实践能力的学生", "先复现基础模型，再替换数据集并记录参数对结果的影响。", "进阶", 4, 19),
            ("大语言模型应用开发", "何俊", "人工智能", "人民邮电出版社", "介绍提示工程、RAG、智能体与大模型应用系统开发。", "紧跟生成式 AI；包含知识库问答；强调落地开发。", "Python 开发者、AI 应用方向学生", "从 API 调用开始，再完成一个具备检索和工具调用的校园助手。", "进阶", 3, 24),
            ("数据分析与可视化", "林晓", "数据科学", "机械工业出版社", "利用 Pandas、Matplotlib 和 Seaborn 完成数据清洗与可视化。", "案例直观；覆盖分析全流程；适合报告和竞赛。", "希望掌握数据处理的各专业学生", "选择一份校园数据，完成清洗、探索分析和可视化报告。", "入门", 5, 17),
            ("SQL 必知必会", "Ben Forta", "数据库", "人民邮电出版社", "以短小章节讲解 SQL 查询、联结、聚合和数据更新。", "节奏轻快；示例集中；适合快速掌握 SQL。", "数据库初学者和后端开发学生", "每天练习 3 至 5 条查询，并尝试解释执行结果。", "入门", 6, 21),
            ("Java 程序设计基础", "张跃平", "软件开发", "清华大学出版社", "系统讲解 Java 语法、面向对象、集合与异常处理。", "面向对象讲解完整；练习充足；衔接企业开发。", "软件技术专业新生", "通过学生管理系统练习类设计、集合操作和文件存储。", "入门", 5, 14),
            ("Vue.js 前端开发", "唐海峰", "软件开发", "电子工业出版社", "从组件、路由到状态管理，完成现代前端单页应用。", "组件化思维；项目完整；与后端 API 对接。", "已有 HTML、CSS、JavaScript 基础的学生", "先拆分页面组件，再连接 FastAPI 接口完成前后端分离项目。", "进阶", 4, 18),
            ("网络安全基础", "刘建伟", "网络技术", "高等教育出版社", "介绍密码学、Web 安全、访问控制和常见攻击防护。", "安全概念系统；结合真实风险；强调合规实验。", "网络技术、软件开发及信息安全学生", "在合法本地实验环境中复现漏洞原理，并整理防护清单。", "进阶", 3, 13),
            ("Git 与团队协作", "高鹏", "软件开发", "人民邮电出版社", "掌握版本控制、分支策略、代码评审和团队协作流程。", "命令实用；冲突案例清晰；贴近真实项目协作。", "所有需要完成团队项目的学生", "将课程项目纳入 Git 管理，实践功能分支、合并和版本发布。", "入门", 6, 16),
            ("操作系统原理", "汤小丹", "计算机基础", "西安电子科技大学出版社", "讲解进程、内存、文件系统和设备管理等核心原理。", "体系完整；理论严谨；适合专升本与专业课学习。", "有计算机基础、准备深入系统方向的学生", "结合 Linux 命令观察进程和内存，把抽象概念对应到实际系统。", "进阶", 4, 15),
            ("云计算与容器技术", "方志朋", "软件开发", "电子工业出版社", "介绍 Docker、容器编排、云服务与应用部署流程。", "部署导向；案例完整；覆盖现代工程环境。", "后端开发、运维与云计算方向学生", "把自己的 Web 项目制作成 Docker 镜像并完成本地部署。", "进阶", 3, 12),
            ("创新创业项目实践", "郑立", "职业规划", "高等教育出版社", "从需求发现、商业模式到路演，指导学生完成创新项目。", "工具模板丰富；突出用户调研；适合竞赛和答辩。", "参加创新创业竞赛或课程项目的学生", "围绕真实校园痛点访谈用户，用一页纸持续验证项目价值。", "入门", 5, 7),
            ("高效学习与时间管理", "周敏", "职业规划", "浙江大学出版社", "讲解目标拆解、专注学习、复盘与长期习惯养成。", "方法易执行；适合大学节奏；提供复盘模板。", "希望改善学习效率和自我管理的学生", "选择一个学习目标，使用周计划和每日复盘连续实践四周。", "入门", 8, 10),
        ]
        existing_books = {book.title: book for book in db.query(Book).all()}
        for index, item in enumerate(books, 1):
            title, author, category, publisher, desc, highlights, suitable, advice, difficulty, stock, borrows = item
            book = existing_books.get(title)
            if not book:
                book = Book(
                    title=title,
                    cover_url=f"https://picsum.photos/seed/library{index}/420/560",
                    total_count=stock,
                    available_count=stock,
                    borrow_count=borrows,
                )
                db.add(book)
            book.author = author
            book.category = category
            book.publisher = publisher
            book.description = desc
            book.highlights = highlights
            book.suitable_for = suitable
            book.learning_advice = advice
            book.difficulty = difficulty
        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed_database()
    yield


app = FastAPI(title="书伴AI——校园图书借阅与智能推荐系统", lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SESSION_SECRET", "book-ai-library-demo-secret"),
    same_site="lax",
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=600)
    history: list[dict] = Field(default_factory=list)


def flash(request: Request, message: str, category: str = "info") -> None:
    request.session["_flash"] = {"message": message, "category": category}


def current_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get("user_id")
    return db.get(User, user_id) if user_id else None


def render(request: Request, template: str, db: Session, **context):
    user = current_user(request, db)
    context.update(
        {
            "request": request,
            "current_user": user,
            "flash": request.session.pop("_flash", None),
        }
    )
    return templates.TemplateResponse(template, context)


def login_required(request: Request, db: Session) -> User | RedirectResponse:
    user = current_user(request, db)
    if not user:
        flash(request, "请先登录后再进行操作。", "warning")
        return RedirectResponse(f"/login?next={quote(str(request.url.path))}", status_code=303)
    return user


def admin_required(request: Request, db: Session) -> User | RedirectResponse:
    user = current_user(request, db)
    if not user or user.role != "admin":
        flash(request, "该页面仅管理员可访问。", "danger")
        return RedirectResponse("/", status_code=303)
    return user


@app.get("/")
def index(
    request: Request,
    q: str = "",
    category: str = "",
    available: bool = False,
    sort: str = "new",
    db: Session = Depends(get_db),
):
    query = db.query(Book)
    if q.strip():
        keyword = f"%{q.strip()}%"
        query = query.filter(or_(Book.title.like(keyword), Book.author.like(keyword)))
    if category:
        query = query.filter(Book.category == category)
    if available:
        query = query.filter(Book.available_count > 0)
    query = query.order_by(Book.borrow_count.desc() if sort == "popular" else Book.id.desc())
    categories = [row[0] for row in db.query(Book.category).distinct().order_by(Book.category)]
    return render(
        request,
        "index.html",
        db,
        books=query.all(),
        categories=categories,
        q=q,
        selected_category=category,
        available=available,
        sort=sort,
    )


@app.get("/login")
def login_page(request: Request, db: Session = Depends(get_db)):
    if current_user(request, db):
        return RedirectResponse("/", status_code=303)
    return render(request, "login.html", db, next=request.query_params.get("next", "/"))


@app.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    next: str = Form("/"),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.username == username.strip()).first()
    if not user or not verify_password(password, user.password):
        flash(request, "用户名或密码错误。", "danger")
        return RedirectResponse("/login", status_code=303)
    request.session["user_id"] = user.id
    flash(request, f"欢迎回来，{user.username}！", "success")
    safe_next = next if next.startswith("/") and not next.startswith("//") else "/"
    return RedirectResponse(safe_next, status_code=303)


@app.get("/register")
def register_page(request: Request, db: Session = Depends(get_db)):
    return render(request, "register.html", db)


@app.post("/register")
def register(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
):
    username = username.strip()
    if len(username) < 3 or len(password) < 6:
        flash(request, "用户名至少 3 位，密码至少 6 位。", "warning")
        return RedirectResponse("/register", status_code=303)
    if password != confirm_password:
        flash(request, "两次输入的密码不一致。", "warning")
        return RedirectResponse("/register", status_code=303)
    if db.query(User).filter(User.username == username).first():
        flash(request, "用户名已存在，请更换。", "danger")
        return RedirectResponse("/register", status_code=303)
    user = User(username=username, password=hash_password(password), role="user")
    db.add(user)
    db.commit()
    flash(request, "注册成功，请登录。", "success")
    return RedirectResponse("/login", status_code=303)


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    request.session["_flash"] = {"message": "已安全退出登录。", "category": "success"}
    return RedirectResponse("/", status_code=303)


@app.get("/books/{book_id}")
def book_detail(request: Request, book_id: int, db: Session = Depends(get_db)):
    book = db.get(Book, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="图书不存在")
    related = (
        db.query(Book)
        .filter(Book.category == book.category, Book.id != book.id)
        .order_by(Book.borrow_count.desc())
        .limit(4)
        .all()
    )
    if len(related) < 4:
        related_ids = [item.id for item in related] + [book.id]
        related.extend(
            db.query(Book)
            .filter(Book.id.notin_(related_ids))
            .order_by(Book.borrow_count.desc())
            .limit(4 - len(related))
            .all()
        )
    return render(request, "detail.html", db, book=book, related_books=related)


@app.post("/api/ai-chat")
def library_chat(payload: ChatRequest, db: Session = Depends(get_db)):
    message = payload.message.strip()
    if not message:
        return JSONResponse({"error": "请输入你想咨询的问题。"}, status_code=400)
    books = db.query(Book).order_by(Book.borrow_count.desc()).all()
    result = chat_with_library(message, books, payload.history)
    return {
        "answer": result["answer"],
        "mode": result.get("mode", "local"),
        "books": [
            {
                **item,
                "url": f"/books/{item['book_id']}",
            }
            for item in result.get("books", [])
            if item.get("book_id")
        ],
    }


@app.post("/books/{book_id}/borrow")
def borrow_book(request: Request, book_id: int, db: Session = Depends(get_db)):
    user = login_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    if user.role == "admin":
        flash(request, "管理员账号不参与图书借阅。", "warning")
        return RedirectResponse(f"/books/{book_id}", status_code=303)
    book = db.get(Book, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="图书不存在")
    existing = (
        db.query(BorrowRecord)
        .filter(
            BorrowRecord.user_id == user.id,
            BorrowRecord.book_id == book.id,
            BorrowRecord.status == "borrowing",
        )
        .first()
    )
    if existing:
        flash(request, "你已经借阅了这本书，请归还后再借。", "warning")
    elif book.available_count <= 0:
        flash(request, "当前图书已无库存。", "danger")
    else:
        try:
            book.available_count -= 1
            book.borrow_count += 1
            db.add(BorrowRecord(user_id=user.id, book_id=book.id, status="borrowing"))
            db.commit()
            flash(request, "借阅成功，可在“我的借阅”中查看。", "success")
        except Exception:
            db.rollback()
            flash(request, "借阅失败，请稍后重试。", "danger")
    return RedirectResponse(f"/books/{book_id}", status_code=303)


@app.get("/my-borrows")
def my_borrows(
    request: Request,
    status: str = "",
    db: Session = Depends(get_db),
):
    user = login_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    query = (
        db.query(BorrowRecord)
        .options(joinedload(BorrowRecord.book))
        .filter(BorrowRecord.user_id == user.id)
    )
    if status in {"borrowing", "returned"}:
        query = query.filter(BorrowRecord.status == status)
    records = query.order_by(BorrowRecord.borrow_time.desc()).all()
    return render(request, "my_borrows.html", db, records=records, status=status)


@app.post("/borrows/{record_id}/return")
def return_book(request: Request, record_id: int, db: Session = Depends(get_db)):
    user = login_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    record = (
        db.query(BorrowRecord)
        .options(joinedload(BorrowRecord.book))
        .filter(BorrowRecord.id == record_id, BorrowRecord.user_id == user.id)
        .first()
    )
    if not record:
        raise HTTPException(status_code=404, detail="借阅记录不存在")
    if record.status == "returned":
        flash(request, "该图书已归还，无需重复操作。", "warning")
    else:
        record.status = "returned"
        record.return_time = datetime.now()
        record.book.available_count = min(record.book.available_count + 1, record.book.total_count)
        db.commit()
        flash(request, "归还成功，感谢爱护图书。", "success")
    return RedirectResponse("/my-borrows", status_code=303)


@app.get("/ai-recommend")
def ai_recommend_page(request: Request, db: Session = Depends(get_db)):
    user = login_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    records = (
        db.query(AIRecommendRecord)
        .filter(AIRecommendRecord.user_id == user.id)
        .order_by(AIRecommendRecord.created_at.desc())
        .limit(5)
        .all()
    )
    return render(request, "ai_recommend.html", db, recommendations=None, records=records)


@app.post("/ai-recommend/interest")
def ai_recommend_interest(
    request: Request,
    interest: str = Form(...),
    db: Session = Depends(get_db),
):
    user = login_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    interest = interest.strip()
    if len(interest) < 5:
        flash(request, "请至少输入 5 个字描述你的兴趣或学习目标。", "warning")
        return RedirectResponse("/ai-recommend", status_code=303)
    books = db.query(Book).all()
    recommendations = recommend_books_by_interest(interest, books)
    db.add(
        AIRecommendRecord(
            user_id=user.id,
            recommend_type="interest",
            input_text=interest,
            output_text=json.dumps(recommendations, ensure_ascii=False),
        )
    )
    db.commit()
    return render(
        request,
        "ai_recommend.html",
        db,
        recommendations=recommendations,
        interest=interest,
        records=[],
        recommend_title="根据兴趣生成的推荐",
    )


@app.post("/ai-recommend/history")
def ai_recommend_history(request: Request, db: Session = Depends(get_db)):
    user = login_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    history_books = (
        db.query(Book)
        .join(BorrowRecord, BorrowRecord.book_id == Book.id)
        .filter(BorrowRecord.user_id == user.id)
        .distinct()
        .all()
    )
    if not history_books:
        flash(request, "暂无借阅记录，请先借阅图书或输入兴趣进行推荐。", "warning")
        return RedirectResponse("/ai-recommend", status_code=303)
    books = db.query(Book).all()
    recommendations = recommend_books_by_history(history_books, books)
    history_text = "、".join(book.title for book in history_books)
    db.add(
        AIRecommendRecord(
            user_id=user.id,
            recommend_type="history",
            input_text=history_text,
            output_text=json.dumps(recommendations, ensure_ascii=False),
        )
    )
    db.commit()
    return render(
        request,
        "ai_recommend.html",
        db,
        recommendations=recommendations,
        interest="",
        records=[],
        recommend_title="根据借阅历史生成的个性化推荐",
    )


@app.get("/admin/books")
def admin_books(request: Request, edit_id: int | None = None, db: Session = Depends(get_db)):
    user = admin_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    edit_book = db.get(Book, edit_id) if edit_id else None
    books = db.query(Book).order_by(Book.id.desc()).all()
    return render(request, "admin_books.html", db, books=books, edit_book=edit_book)


def _validate_book_counts(total_count: int, available_count: int) -> bool:
    return total_count >= 0 and 0 <= available_count <= total_count


@app.post("/admin/books/add")
def admin_add_book(
    request: Request,
    title: str = Form(...),
    author: str = Form(...),
    category: str = Form(...),
    publisher: str = Form(...),
    description: str = Form(...),
    highlights: str = Form(""),
    suitable_for: str = Form(""),
    learning_advice: str = Form(""),
    difficulty: str = Form("入门"),
    cover_url: str = Form(...),
    total_count: int = Form(...),
    available_count: int = Form(...),
    db: Session = Depends(get_db),
):
    user = admin_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    if not all(x.strip() for x in [title, author, category, publisher, description, cover_url]):
        flash(request, "图书信息不能为空。", "warning")
    elif not _validate_book_counts(total_count, available_count):
        flash(request, "库存数量不合法，可借数量不能超过总库存。", "danger")
    else:
        db.add(
            Book(
                title=title.strip(),
                author=author.strip(),
                category=category.strip(),
                publisher=publisher.strip(),
                description=description.strip(),
                highlights=highlights.strip(),
                suitable_for=suitable_for.strip(),
                learning_advice=learning_advice.strip(),
                difficulty=difficulty.strip() or "入门",
                cover_url=cover_url.strip(),
                total_count=total_count,
                available_count=available_count,
            )
        )
        db.commit()
        flash(request, "图书新增成功。", "success")
    return RedirectResponse("/admin/books", status_code=303)


@app.post("/admin/books/{book_id}/edit")
def admin_edit_book(
    request: Request,
    book_id: int,
    title: str = Form(...),
    author: str = Form(...),
    category: str = Form(...),
    publisher: str = Form(...),
    description: str = Form(...),
    highlights: str = Form(""),
    suitable_for: str = Form(""),
    learning_advice: str = Form(""),
    difficulty: str = Form("入门"),
    cover_url: str = Form(...),
    total_count: int = Form(...),
    available_count: int = Form(...),
    db: Session = Depends(get_db),
):
    user = admin_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    book = db.get(Book, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="图书不存在")
    active_count = (
        db.query(BorrowRecord)
        .filter(BorrowRecord.book_id == book.id, BorrowRecord.status == "borrowing")
        .count()
    )
    if not _validate_book_counts(total_count, available_count) or total_count - available_count != active_count:
        flash(request, f"库存不一致：当前有 {active_count} 本借阅中，总库存减可借库存应等于该数量。", "danger")
        return RedirectResponse(f"/admin/books?edit_id={book_id}", status_code=303)
    book.title = title.strip()
    book.author = author.strip()
    book.category = category.strip()
    book.publisher = publisher.strip()
    book.description = description.strip()
    book.highlights = highlights.strip()
    book.suitable_for = suitable_for.strip()
    book.learning_advice = learning_advice.strip()
    book.difficulty = difficulty.strip() or "入门"
    book.cover_url = cover_url.strip()
    book.total_count = total_count
    book.available_count = available_count
    db.commit()
    flash(request, "图书信息已更新。", "success")
    return RedirectResponse("/admin/books", status_code=303)


@app.post("/admin/books/{book_id}/delete")
def admin_delete_book(request: Request, book_id: int, db: Session = Depends(get_db)):
    user = admin_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    book = db.get(Book, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="图书不存在")
    if db.query(BorrowRecord).filter(BorrowRecord.book_id == book.id).count():
        flash(request, "该图书已有借阅记录，为保证数据完整性不能删除。", "danger")
    else:
        db.delete(book)
        db.commit()
        flash(request, "图书已删除。", "success")
    return RedirectResponse("/admin/books", status_code=303)


@app.get("/admin/borrows")
def admin_borrows(request: Request, status: str = "", db: Session = Depends(get_db)):
    user = admin_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    query = db.query(BorrowRecord).options(
        joinedload(BorrowRecord.user), joinedload(BorrowRecord.book)
    )
    if status in {"borrowing", "returned"}:
        query = query.filter(BorrowRecord.status == status)
    records = query.order_by(BorrowRecord.borrow_time.desc()).all()
    return render(request, "admin_borrows.html", db, records=records, status=status)


@app.post("/admin/borrows/{record_id}/status")
def admin_update_borrow(
    request: Request,
    record_id: int,
    status: str = Form(...),
    db: Session = Depends(get_db),
):
    user = admin_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    record = db.query(BorrowRecord).options(joinedload(BorrowRecord.book)).get(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="借阅记录不存在")
    if status not in {"borrowing", "returned"}:
        flash(request, "无效的借阅状态。", "danger")
    elif status != record.status:
        if status == "returned":
            record.book.available_count = min(record.book.available_count + 1, record.book.total_count)
            record.return_time = datetime.now()
        elif record.book.available_count <= 0:
            flash(request, "库存不足，无法恢复为借阅中。", "danger")
            return RedirectResponse("/admin/borrows", status_code=303)
        else:
            record.book.available_count -= 1
            record.return_time = None
        record.status = status
        db.commit()
        flash(request, "借阅状态已更新。", "success")
    return RedirectResponse("/admin/borrows", status_code=303)


@app.get("/admin/stats")
def stats(request: Request, db: Session = Depends(get_db)):
    user = admin_required(request, db)
    if isinstance(user, RedirectResponse):
        return user
    summary = {
        "book_types": db.query(Book).count(),
        "total_stock": db.query(func.sum(Book.total_count)).scalar() or 0,
        "available_stock": db.query(func.sum(Book.available_count)).scalar() or 0,
        "low_stock": db.query(Book).filter(Book.available_count <= 1).count(),
        "total_borrows": db.query(BorrowRecord).count(),
        "borrowing": db.query(BorrowRecord).filter(BorrowRecord.status == "borrowing").count(),
        "returned": db.query(BorrowRecord).filter(BorrowRecord.status == "returned").count(),
    }
    categories = (
        db.query(Book.category, func.count(Book.id))
        .group_by(Book.category)
        .order_by(func.count(Book.id).desc())
        .all()
    )
    popular = db.query(Book).order_by(Book.borrow_count.desc()).limit(5).all()
    return render(request, "stats.html", db, summary=summary, categories=categories, popular=popular)


@app.get("/health")
def health():
    return {"status": "ok", "service": "book-ai-library"}
