const customerBody = document.getElementById("customerBody");
const countText = document.getElementById("countText");

let currentItems = [];

function initDefaultDate() {
  const today = new Date().toISOString().slice(0, 10);
  const from = document.getElementById("dateFromInput");
  const to = document.getElementById("dateToInput");
  if (from && !from.value) from.value = today;
  if (to && !to.value) to.value = today;
}


function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, s => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;"
  }[s]));
}

function getParams() {
  const params = new URLSearchParams();
  const keyword = document.getElementById("keywordInput").value.trim();
  const industry = document.getElementById("industryInput").value.trim();
  const priority = document.getElementById("priorityInput").value;
  const dateFrom = document.getElementById("dateFromInput").value;
  const dateTo = document.getElementById("dateToInput").value;
  const limit = document.getElementById("limitInput").value || "500";

  if (keyword) params.set("keyword", keyword);
  if (industry) params.set("industry", industry);
  if (priority) params.set("priority", priority);
  if (dateFrom) params.set("date_from", dateFrom);
  if (dateTo) params.set("date_to", dateTo);
  params.set("limit", limit);

  return params;
}

async function loadCustomers() {
  customerBody.innerHTML = `<tr><td colspan="7" class="empty">正在加载...</td></tr>`;

  const ok = await checkLoginOrRedirect();
  if (!ok) return;

  try {
    const params = getParams();
    const res = await waAuthFetch(`/api/whatsapp/salewisely/customers?${params.toString()}`);
    const data = await res.json();

    currentItems = data.items || [];
    countText.textContent = currentItems.length + " 个";

    if (!currentItems.length) {
      customerBody.innerHTML = `<tr><td colspan="7" class="empty">暂无符合条件的客户</td></tr>`;
      return;
    }

    customerBody.innerHTML = currentItems.map(item => `
      <tr>
        <td>
          <strong>${esc(item.sale_phone)}</strong>
        </td>
        <td>
          <div class="company">${esc(item.company_name || item.sale_name || "-")}</div>
          <div class="sub">ID ${esc(item.id)}｜${esc(item.source || "-")}</div>
        </td>
        <td>${esc(item.industry || "-")}</td>
        <td>${esc(item.email || "-")}</td>
        <td>${item.website ? `<a href="${esc(item.website)}" target="_blank">${esc(item.website)}</a>` : "-"}</td>
        <td>${esc(item.priority || "-")}</td>
        <td>
          <div class="message">${esc(item.first_message || "")}</div>
        </td>
      </tr>
    `).join("");
  } catch (e) {
    customerBody.innerHTML = `<tr><td colspan="7" class="empty">加载失败：${esc(e.message)}</td></tr>`;
  }
}

function exportCsv() {
  const params = getParams();
  window.open(`/api/whatsapp/salewisely/export-csv?${params.toString()}`, "_blank");
}

async function copyPhones() {
  const phones = currentItems.map(i => i.sale_phone).filter(Boolean).join("\n");

  if (!phones) {
    alert("没有可复制的手机号");
    return;
  }

  await navigator.clipboard.writeText(phones);
  alert("已复制 " + currentItems.length + " 个手机号");
}

document.getElementById("searchBtn").addEventListener("click", loadCustomers);
document.getElementById("exportBtn").addEventListener("click", exportCsv);
document.getElementById("copyPhonesBtn").addEventListener("click", copyPhones);

initDefaultDate();
loadCustomers();
