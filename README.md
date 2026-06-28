# 书伴AI——校园图书借阅与智能推荐系统

杭州科技职业技术学院《AI 项目开发》课程大作业。项目面向校园学生和图书管理员，完成“注册登录 → 浏览搜索 → 借阅图书 → AI 推荐 → 归还图书 → 后台管理 → 数据统计”的完整业务流程。

## 一、项目功能

- 用户注册、登录、Session 登录状态与角色权限
- 图书卡片浏览、名称/作者搜索、分类筛选、库存筛选、热门排序
- 图书详情、库存校验、借阅与归还
- 个人借阅记录及状态筛选
- 根据兴趣生成 AI 图书推荐
- 根据历史借阅生成相似或进阶推荐
- 首页悬浮式 AI 图书馆对话助手，可连续咨询并直接打开推荐图书
- DeepSeek API 调用失败或未配置时自动使用本地推荐算法
- AI 推荐记录保存至 SQLite
- 管理员新增、编辑、删除图书
- 管理员查看全部借阅记录并修改状态
- 馆藏、库存、分类和热门图书统计
- 24 本初始化馆藏，每本包含内容亮点、适合人群、阅读建议和关联推荐

## 二、技术栈

- 后端：FastAPI
- 数据库：SQLite + SQLAlchemy
- 前端：HTML + CSS + JavaScript
- 模板：Jinja2
- AI：DeepSeek Chat API / 本地关键词与热度推荐

## 三、目录结构

```text
book_ai_library/
├── app.py
├── database.py
├── models.py
├── ai_service.py
├── requirements.txt
├── README.md
├── .env.example
├── templates/
├── static/
│   ├── css/style.css
│   └── js/main.js
└── data/
    └── library.db（首次运行自动创建）
```

## 四、安装与运行

建议使用 Python 3.10 或更高版本。

```bash
cd book_ai_library
python -m venv .venv
source .venv/bin/activate
cp .env.example .env
python start.py
```

`start.py` 会自动检查并安装缺少的依赖，然后启动完整项目。以后再次运行时，只需要：

```bash
python start.py
```

在 macOS 中，也可以直接双击项目目录中的 `启动书伴AI.command`。启动后系统会自动打开浏览器。

Windows 激活虚拟环境并启动：

```powershell
.venv\Scripts\activate
python start.py
```

浏览器访问：<http://127.0.0.1:8000>

系统第一次启动会自动创建 `data/library.db`，初始化 3 个账号和 12 本测试图书。

## 五、DeepSeek 配置

项目不配置 API Key 也能完整运行，系统会使用本地模拟推荐，适合离线答辩。

需要真实调用 DeepSeek 时，编辑 `.env`：

```env
DEEPSEEK_API_KEY=你的API_Key
DEEPSEEK_API_URL=https://api.deepseek.com/chat/completions
DEEPSEEK_MODEL=deepseek-chat
```

API Key 不会写入代码，也不应提交到公开仓库。若 API 超时、网络失败或返回格式异常，系统会自动降级到本地推荐。

## 六、默认账号

| 角色 | 用户名 | 密码 |
|---|---|---|
| 普通用户 | student1 | 123456 |
| 普通用户 | student2 | 123456 |
| 管理员 | admin | admin123 |

密码在数据库中以 PBKDF2 哈希保存，不使用明文。

## 七、课程答辩演示流程

1. 启动项目，打开首页。
2. 使用 `student1 / 123456` 登录。
3. 浏览图书卡片，搜索“人工智能”，选择分类或热门排序。
4. 打开首页右下角“问问书伴”，输入“推荐适合零基础学 AI 的书”，点击推荐结果链接。
5. 点击一本图书进入详情页，展示内容亮点、适合人群、阅读建议和相关推荐。
6. 点击“立即借阅”，进入“我的借阅”查看新记录。
7. 进入“AI 推荐”页面。
8. 输入：“我想学习 Python、人工智能和深度学习，适合入门的书有哪些？”
9. 点击“生成 AI 推荐”，讲解推荐理由、适合人群和学习建议。
10. 点击“根据我的借阅记录推荐”，演示基于历史的个性化推荐。
11. 返回“我的借阅”，归还刚才借阅的图书。
12. 退出后使用 `admin / admin123` 登录。
13. 进入“图书管理”，新增一本图书并演示编辑功能。
14. 进入“借阅管理”，查看全部记录并演示管理员修改状态。
15. 进入“数据统计”，展示分类分布和热门借阅 TOP5。

## 八、主要数据表

- `users`：用户、密码哈希、角色
- `books`：图书资料、总库存、可借库存、累计借阅次数
- `borrow_records`：用户借阅和归还记录
- `ai_recommend_records`：兴趣推荐和历史推荐记录

## 九、异常处理说明

- 未登录访问个人页面时自动跳转登录页
- 普通用户不能访问管理员后台
- 库存为 0 时禁止借阅
- 同一用户不能重复借阅同一本未归还图书
- 重复归还不会重复增加库存
- 删除存在借阅记录的图书会被拒绝，避免破坏历史数据
- 管理员修改库存时会校验“总库存 - 可借库存 = 当前借阅中数量”
- AI API 失败时自动降级，不影响现场演示

## 十、重置演示数据

停止服务后删除 `data/library.db`，再次启动项目即可重新生成默认账号和测试图书：

```bash
rm data/library.db
python start.py
```
