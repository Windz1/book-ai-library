document.addEventListener("DOMContentLoaded", () => {
  const toggle = document.querySelector(".nav-toggle");
  const links = document.querySelector(".nav-links");
  toggle?.addEventListener("click", () => links?.classList.toggle("open"));

  document.querySelector(".flash-close")?.addEventListener("click", (event) => {
    event.currentTarget.parentElement.remove();
  });

  window.setTimeout(() => {
    const flash = document.querySelector(".flash");
    if (flash) flash.remove();
  }, 5000);

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  const textarea = document.querySelector('textarea[name="interest"]');
  document.querySelectorAll("[data-prompt]").forEach((button) => {
    button.addEventListener("click", () => {
      if (textarea) {
        textarea.value = button.dataset.prompt;
        textarea.focus();
      }
    });
  });

  const chatPanel = document.querySelector(".chat-panel");
  const chatLauncher = document.querySelector(".chat-launcher");
  const chatClose = document.querySelector(".chat-close");
  const chatForm = document.querySelector(".chat-form");
  const chatInput = chatForm?.querySelector("textarea");
  const chatMessages = document.querySelector(".chat-messages");
  const chatHistory = [];

  // 初始欢迎消息的打字机效果
  let welcomeTyped = false;
  const welcomeMessage = "你好！我已经连接校园图书馆，可以帮你找书、规划学习路径，并提供可直接打开的馆藏链接。";
  
  chatLauncher?.addEventListener("click", () => {
    chatPanel?.classList.add("open");
    chatLauncher.hidden = true;
    chatInput?.focus();
    
    // 第一次打开时播放欢迎消息打字效果
    if (!welcomeTyped) {
      welcomeTyped = true;
      const firstMessage = chatMessages.querySelector(".chat-message.assistant:first-child div span");
      if (firstMessage) {
        const text = firstMessage.textContent || welcomeMessage;
        typeWriter(firstMessage, text, 25);
      }
    }
  });
  chatClose?.addEventListener("click", () => {
    chatPanel?.classList.remove("open");
    chatLauncher.hidden = false;
  });

  // 打字机效果函数
  function typeWriter(element, text, speed, callback) {
    let i = 0;
    element.innerHTML = "";
    function type() {
      if (i < text.length) {
        element.innerHTML += text.charAt(i);
        i++;
        chatMessages.scrollTop = chatMessages.scrollHeight;
        setTimeout(type, speed);
      } else if (callback) {
        callback();
      }
    }
    type();
  }

  function appendMessage(role, text, books, useTyping) {
    books = books || [];
    useTyping = useTyping || false;
    
    const wrapper = document.createElement("div");
    wrapper.className = "chat-message " + role;
    const bubble = document.createElement("div");
    const content = document.createElement("span");
    bubble.appendChild(content);
    wrapper.appendChild(bubble);
    chatMessages.appendChild(wrapper);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    
    if (useTyping && role === "assistant") {
      // 打字机效果显示文字
      typeWriter(content, text, 25, function() {
        // 文字打完后显示图书卡片
        if (books.length > 0) {
          const list = document.createElement("div");
          list.className = "chat-books";
          for (let i = 0; i < books.length; i++) {
            const book = books[i];
            const link = document.createElement("a");
            link.className = "chat-book-link";
            link.href = book.url;
            const title = document.createElement("strong");
            title.textContent = book.title;
            const arrow = document.createElement("span");
            arrow.textContent = "查看 →";
            const reason = document.createElement("small");
            reason.textContent = book.reason || "打开查看馆藏详情";
            link.appendChild(title);
            link.appendChild(arrow);
            link.appendChild(reason);
            list.appendChild(link);
          }
          bubble.appendChild(list);
          chatMessages.scrollTop = chatMessages.scrollHeight;
        }
      });
    } else {
      // 普通显示
      content.textContent = text;
      if (books.length > 0) {
        const list = document.createElement("div");
        list.className = "chat-books";
        for (let i = 0; i < books.length; i++) {
          const book = books[i];
          const link = document.createElement("a");
          link.className = "chat-book-link";
          link.href = book.url;
          const title = document.createElement("strong");
          title.textContent = book.title;
          const arrow = document.createElement("span");
          arrow.textContent = "查看 →";
          const reason = document.createElement("small");
          reason.textContent = book.reason || "打开查看馆藏详情";
          link.appendChild(title);
          link.appendChild(arrow);
          link.appendChild(reason);
          list.appendChild(link);
        }
        bubble.appendChild(list);
      }
      chatMessages.scrollTop = chatMessages.scrollHeight;
    }
    
    return wrapper;
  }

  const sendChat = async (message) => {
    const clean = message.trim();
    if (!clean || !chatForm) return;
    appendMessage("user", clean);
    chatHistory.push({ role: "user", content: clean });
    chatInput.value = "";
    chatForm.querySelector("button").disabled = true;
    const typing = appendMessage("assistant typing", "正在查询馆藏并生成建议…");
    try {
      const response = await fetch("/api/ai-chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: clean, history: chatHistory.slice(-6) }),
      });
      const data = await response.json();
      typing.remove();
      if (!response.ok) throw new Error(data.error || "请求失败");
      appendMessage("assistant", data.answer, data.books || [], true);
      chatHistory.push({ role: "assistant", content: data.answer });
    } catch (error) {
      typing.remove();
      appendMessage("assistant", "暂时无法完成查询：" + error.message, [], true);
    } finally {
      chatForm.querySelector("button").disabled = false;
      chatInput.focus();
    }
  };

  chatForm?.addEventListener("submit", (event) => {
    event.preventDefault();
    sendChat(chatInput.value);
  });
  chatInput?.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      chatForm.requestSubmit();
    }
  });
  document.querySelectorAll(".chat-suggestions button").forEach((button) => {
    button.addEventListener("click", () => sendChat(button.textContent));
  });
});
