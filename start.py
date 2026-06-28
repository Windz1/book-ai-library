"""书伴AI 项目一键启动文件。

使用方式：
    python start.py
"""

import importlib.util
import socket
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent
REQUIREMENTS_FILE = PROJECT_DIR / "requirements.txt"


def ensure_dependencies() -> None:
    """首次运行缺少依赖时，自动安装 requirements.txt。"""
    required_modules = ("fastapi", "uvicorn", "sqlalchemy", "jinja2", "dotenv")
    missing = [
        module
        for module in required_modules
        if importlib.util.find_spec(module) is None
    ]

    if not missing:
        return

    print("检测到项目依赖未安装，正在自动安装……")
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "-r", str(REQUIREMENTS_FILE)],
        cwd=PROJECT_DIR,
    )


def main() -> None:
    ensure_dependencies()

    import uvicorn

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if sock.connect_ex(("127.0.0.1", 8000)) == 0:
            print("8000 端口已有服务运行，请先关闭原服务后再启动。")
            print("如果书伴AI已经启动，可直接访问：http://127.0.0.1:8000")
            return

    print("=" * 56)
    print("书伴AI——校园图书借阅与智能推荐系统")
    print("访问地址：http://127.0.0.1:8000")
    print("按 Ctrl+C 停止服务")
    print("=" * 56)

    # 服务启动后自动打开浏览器，课程演示时无需手动输入地址。
    threading.Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:8000")).start()

    # 使用导入字符串才能支持开发模式自动重载。
    uvicorn.run(
        "app:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        app_dir=str(PROJECT_DIR),
    )


if __name__ == "__main__":
    main()
