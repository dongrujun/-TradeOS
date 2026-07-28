const API_BASE = "";

let conversations = [];
let currentPhone = "";

const conversationList = document.getElementById("conversationList");
const messageList = document.getElementById("messageList");
const chatTitle = document.getElementById("chatTitle");
const chatSubTitle = document.getElementById("chatSubTitle");
const replyInput = document.getElementById("replyInput");
const replyResult = document.getElementById("replyResult");

function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, s => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;"
  }[s]));
}

function fmtTime(v) {
  if (!v) return "";
  try {
    return new Date(v).toLocaleString();
  } catch (e) {
    return v;
  }
}

async function loadConversations() {
  conversationList.innerHTML = `<div class="empty">正在加载会话...</div>`;

  try {
    const res = await waAuthFetch(`${API_BASE}/api/whatsapp/conversations`);
    const data = await res.json();

    conversations = data.items || [];

    if (!conversations.length) {
      conversationList.innerHTML = `<div class="empty">暂无会话。收到客户消息后会显示在这里。</div>`;
      return;
    }

    conversationList.innerHTML = conversations.map(item => {
      const name = item.company_name || item.contact_name || item.phone || "未知客户";
      const active = item.phone === currentPhone ? "active" : "";
      return `
        <div class="conversation-item ${active}" data-phone="${esc(item.phone)}">
          <div class="conv-top">
            <div>
              <div class="conv-name">${esc(name)}</div>
              <div class="conv-phone">${esc(item.phone)}</div>
            </div>
            <span class="badge">${esc(item.direction || "-")}</span>
          </div>
          <div class="conv-last">${esc(item.message_text || "")}</div>
        </div>
      `;
    }).join("");

    document.querySelectorAll(".conversation-item").forEach(el => {
      el.addEventListener("click", () => {
        currentPhone = el.dataset.phone;
        loadMessages(currentPhone);
        loadConversations();
      });
    });

    if (!currentPhone && conversations[0]) {
      currentPhone = conversations[0].phone;
      await loadMessages(currentPhone);
      await loadConversations();
    }
  } catch (e) {
    conversationList.innerHTML = `<div class="empty">加载失败：${esc(e.message)}</div>`;
  }
}

async function loadMessages(phone) {
  if (!phone) return;

  chatTitle.textContent = phone;
  chatSubTitle.textContent = "正在加载聊天记录...";
  messageList.innerHTML = `<div class="empty">正在加载消息...</div>`;

  try {
    const res = await waAuthFetch(`${API_BASE}/api/whatsapp/messages?phone=${encodeURIComponent(phone)}`);
    const data = await res.json();

    const items = data.items || [];
    chatSubTitle.textContent = `共 ${items.length} 条消息`;

    if (!items.length) {
      messageList.innerHTML = `<div class="empty">暂无聊天记录</div>`;
      return;
    }

    messageList.innerHTML = items.map(msg => {
      const dir = msg.direction === "outbound" ? "outbound" : "inbound";
      return `
        <div class="message-row ${dir}">
          <div class="bubble">
            <div class="msg-text">${esc(msg.message_text || "")}</div>
            <div class="msg-time">${esc(fmtTime(msg.created_at))}</div>
          </div>
        </div>
      `;
    }).join("");

    messageList.scrollTop = messageList.scrollHeight;
  } catch (e) {
    chatSubTitle.textContent = "加载失败";
    messageList.innerHTML = `<div class="empty">加载失败：${esc(e.message)}</div>`;
  }
}

async function sendManualReply() {
  const message = replyInput.value.trim();

  if (!currentPhone) {
    alert("请先选择一个会话");
    return;
  }

  if (!message) {
    alert("请输入回复内容");
    return;
  }

  const btn = document.getElementById("sendReplyBtn");
  btn.disabled = true;
  btn.textContent = "保存中...";

  try {
    const res = await waAuthFetch(`${API_BASE}/api/whatsapp/manual-reply`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        phone: currentPhone,
        message
      })
    });

    const data = await res.json();

    replyResult.style.display = "block";
    replyResult.textContent = JSON.stringify(data, null, 2);

    if (!data.success) {
      throw new Error(data.detail || data.message || "保存失败");
    }

    replyInput.value = "";
    await loadMessages(currentPhone);
    await loadConversations();
  } catch (e) {
    alert("保存失败：" + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "保存人工回复";
  }
}

document.getElementById("refreshConversationsBtn").addEventListener("click", loadConversations);
document.getElementById("refreshMessagesBtn").addEventListener("click", () => loadMessages(currentPhone));
document.getElementById("sendReplyBtn").addEventListener("click", sendManualReply);

document.getElementById("aiDraftBtn").addEventListener("click", () => {
  alert("下一步接入：AI 根据客户消息 + 知识库生成回复，填入输入框。");
});

loadConversations();
