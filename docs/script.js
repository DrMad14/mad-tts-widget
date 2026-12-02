// Accessible Settings Screenshot Tabs (with arrow-key navigation)
const tabButtons = Array.from(document.querySelectorAll('[role="tab"]'));
const tabPanels = Array.from(document.querySelectorAll('[role="tabpanel"]'));

function activateTab(nextBtn) {
  const targetId = nextBtn.getAttribute("aria-controls");
  for (const btn of tabButtons) {
    const selected = btn === nextBtn;
    btn.setAttribute("aria-selected", selected ? "true" : "false");
    btn.tabIndex = selected ? 0 : -1;
  }
  for (const panel of tabPanels) {
    if (panel.id === targetId) {
      panel.removeAttribute("hidden");
    } else {
      panel.setAttribute("hidden", "until-found");
    }
  }
}

for (const btn of tabButtons) {
  btn.addEventListener("click", () => activateTab(btn));
  btn.addEventListener("keydown", (event) => {
    const idx = tabButtons.indexOf(btn);
    if (idx === -1) return;
    let nextIdx = null;
    if (event.key === "ArrowRight") nextIdx = (idx + 1) % tabButtons.length;
    else if (event.key === "ArrowLeft") nextIdx = (idx - 1 + tabButtons.length) % tabButtons.length;
    else if (event.key === "Home") nextIdx = 0;
    else if (event.key === "End") nextIdx = tabButtons.length - 1;
    if (nextIdx !== null) {
      event.preventDefault();
      tabButtons[nextIdx].focus();
      activateTab(tabButtons[nextIdx]);
    }
  });
}

// Native <dialog> Screenshot Lightbox with closedby="any" + Safari fallback
const lightbox = document.getElementById("screenshotLightbox");
const lightboxImg = document.getElementById("lightboxImage");
const lightboxTitle = document.getElementById("lightboxTitle");

if (lightbox && lightboxImg && lightboxTitle) {
  for (const trigger of document.querySelectorAll("[data-zoom-src]")) {
    trigger.addEventListener("click", () => {
      lightboxImg.src = trigger.getAttribute("data-zoom-src") || "";
      lightboxImg.alt = trigger.getAttribute("data-zoom-alt") || "Screenshot preview";
      lightboxTitle.textContent = trigger.getAttribute("data-zoom-title") || "Screenshot";
      lightbox.showModal();
    });
  }

  if (!("closedBy" in HTMLDialogElement.prototype)) {
    lightbox.addEventListener("click", (event) => {
      if (event.target !== lightbox) return;
      const rect = lightbox.getBoundingClientRect();
      const inside =
        rect.top <= event.clientY &&
        event.clientY <= rect.top + rect.height &&
        rect.left <= event.clientX &&
        event.clientX <= rect.left + rect.width;
      if (!inside) lightbox.close();
    });
  }
}

// Copy-command buttons
for (const btn of document.querySelectorAll("[data-copy-target]")) {
  btn.addEventListener("click", async () => {
    const id = btn.getAttribute("data-copy-target");
    const el = id ? document.getElementById(id) : null;
    if (!el) return;
    try {
      await navigator.clipboard.writeText(el.textContent.trim());
      const prev = btn.textContent;
      btn.textContent = "Copied";
      setTimeout(() => {
        btn.textContent = prev;
      }, 1500);
    } catch {
      btn.textContent = "Select & Ctrl+C";
    }
  });
}

// Progressive-enhancement WebMCP tools for AI browser agents
if ("modelContext" in navigator && typeof navigator.modelContext?.registerTool === "function") {
  try {
    navigator.modelContext.registerTool({
      name: "get_download_info",
      description: "Get the latest portable Windows ZIP download URL, version, and system requirements for Mad TTS Widget.",
      inputSchema: { type: "object", properties: {} },
      async execute() {
        return {
          version: "1.2.0",
          downloadUrl: "https://github.com/DrMad14/mad-tts-widget/releases/latest/download/MadTTSWidget-Windows.zip",
          releasesUrl: "https://github.com/DrMad14/mad-tts-widget/releases/latest",
          platform: "Windows 10 / Windows 11 (64-bit)",
          license: "GNU GPLv3",
          pythonRequired: false
        };
      }
    });
    navigator.modelContext.registerTool({
      name: "get_hotkeys_and_media_keys",
      description: "List all 10 rebindable global hotkeys and hardware keyboard media key gestures for Mad TTS Widget.",
      inputSchema: { type: "object", properties: {} },
      async execute() {
        return {
          rebindableHotkeys: [
            { action: "Play Latest Reply", default: "Ctrl+Shift+L" },
            { action: "Play / Pause Toggle", default: "Unset (rebindable)" },
            { action: "Play Clipboard", default: "Ctrl+Shift+C" },
            { action: "Read Highlighted Text", default: "Unset (rebindable)" },
            { action: "Stop Playback", default: "Ctrl+Shift+X" },
            { action: "Skip Forward 1 Sentence", default: "Unset (rebindable)" },
            { action: "Skip Back 1 Sentence", default: "Unset (rebindable)" },
            { action: "Previous (Older) Reply", default: "Unset (rebindable)" },
            { action: "Next (Newer) Reply", default: "Unset (rebindable)" },
            { action: "Toggle Auto-Speak Replies", default: "Unset (rebindable)" }
          ],
          hardwareMediaKeys: [
            { key: "Play/Pause", tap: "Play Latest or Pause/Resume", holdOrDouble: "Double-press: Read highlighted text" },
            { key: "Stop", tap: "Stop playback", holdOrDouble: "—" },
            { key: "Next", tap: "Skip forward 1 sentence", holdOrDouble: "Hold ~0.45s: Next (newer) Antigravity reply" },
            { key: "Prev", tap: "Skip back 1 sentence", holdOrDouble: "Hold ~0.45s: Previous (older) Antigravity reply" }
          ]
        };
      }
    });
  } catch {
    // Ignore if browser restricts experimental WebMCP registration
  }
}
