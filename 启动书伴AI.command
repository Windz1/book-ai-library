#!/bin/zsh

cd "$(dirname "$0")" || exit 1

if [ -x ".venv/bin/python" ]; then
  .venv/bin/python start.py
else
  python3 start.py
fi

echo
echo "服务已停止，按任意键关闭窗口。"
read -k 1
