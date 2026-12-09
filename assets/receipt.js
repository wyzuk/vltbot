"use strict";

const statusLine = document.querySelector("#status");
const details = document.querySelector("#details");
const orderId = document.querySelector("#order-id").textContent;

for (const img of document.querySelectorAll("[data-brand]")) {
  const fallback = () => { if (!img.src.endsWith("/vault.svg")) img.src = "/assets/vault.svg"; };
  img.addEventListener("error", fallback);
  if (img.complete && !img.naturalWidth) fallback();
}

async function copyText(value, label) {
  try {
    await navigator.clipboard.writeText(value);
    statusLine.textContent = label + " copied.";
  } catch {
    details.hidden = false;
    details.focus();
    const start = value === orderId ? details.value.indexOf("Order ID: ") + 10 : 0;
    details.setSelectionRange(start, start + value.length);
    statusLine.textContent = "Use your device’s Copy command for the selected text.";
  }
}

document.querySelector("#copy-id").onclick = () => copyText(orderId, "Order ID");
document.querySelector("#copy-details").onclick = () => copyText(details.value, "Receipt details");

document.querySelector("#download").onclick = async function () {
  this.disabled = true;
  statusLine.textContent = "Preparing PNG…";
  try {
    const paper = document.querySelector("#receipt");
    await Promise.all(Array.from(paper.querySelectorAll("img"), img => img.decode()));
    const canvas = await html2canvas(paper, { scale: 2, backgroundColor: "#0c202b", logging: false });
    const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/png"));
    if (!blob) throw new Error("PNG encoding failed");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "Vaultrix.Shop-" + orderId + ".png";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    statusLine.textContent = "Receipt PNG ready.";
  } catch {
    statusLine.textContent = "Couldn’t create the PNG. Refresh the receipt and try again.";
  } finally {
    this.disabled = false;
  }
};
