/* SE Assistant chat panel. Same-origin fetch sends the session cookie
   by default; nothing extra is required for hosted sign-in. */
(function() {
  "use strict";

  const CHAT_TURNS = 40;
  const CHAT_STORE_LIMIT = 80;
  const CHAT_CHARS = 8000;

  let messages = [];
  let openingMessages = [];
  let isOpen = false;
  let isConfigured = true;
  let configMessage = "";
  let isLoading = false;
  let userLogin = "";
  let projectId = "";
  let haveProject = false;
  let haveSession = false;
  let openingTicket = 0;

  const $panel = document.getElementById("assistantPanel");
  const $toggle = document.getElementById("assistantToggle");
  const $close = document.getElementById("assistantClose");
  const $newChat = document.getElementById("assistantNewChat");
  const $messages = document.getElementById("assistantMessages");
  const $input = document.getElementById("assistantInputText");
  const $send = document.getElementById("assistantSend");

  const SUGGESTIONS = [
    "Add a nurse to the context",
    "What is in the context view?",
    "Which requirements are still open?"
  ];

  const CONTEXT_SUGGESTIONS = [
    "The system delivers temperature-controlled fluid during a procedure",
    "Who or what is outside the system?",
    "What crosses the boundary?"
  ];

  const STAKEHOLDER_SUGGESTIONS = [
    "The gardener needs the seedlings to stay at the set temperature",
    "Who else has a stake?",
    "That list is complete"
  ];

  const REQUIREMENT_SUGGESTIONS = [
    "Write a system requirement for a stakeholder need",
    "Which needs are still untraced?",
    "What should the shall-statement say?"
  ];

  function suggestionList() {
    const greeting = (messages[0] && messages[0].content) || "";
    const lower = greeting.toLowerCase();
    if (lower.indexOf("system requirements") !== -1) {
      return REQUIREMENT_SUGGESTIONS;
    }
    if (lower.indexOf("stakeholder analysis") !== -1) {
      return STAKEHOLDER_SUGGESTIONS;
    }
    if (lower.indexOf("a new project starts with the context diagram") !== -1) {
      return CONTEXT_SUGGESTIONS;
    }
    return SUGGESTIONS;
  }

  function renderMarkdown(text) {
    if (!text) return "";
    text = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    text = text.replace(/```([^`]+)```/g, "<pre><code>$1</code></pre>");
    text = text.replace(/`([^`]+)`/g, "<code>$1</code>");
    text = text.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    text = text.replace(/__([^_]+)__/g, "<strong>$1</strong>");
    text = text.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    text = text.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    text = text.replace(/\n\n/g, "</p><p>");
    text = text.replace(/\n/g, "<br>");
    if (!text.startsWith("<pre>") && !text.startsWith("<p>")) {
      text = "<p>" + text + "</p>";
    }
    return text;
  }

  function storageKey() {
    return "sx-chat:" + (userLogin || "") + ":" + (projectId || "model");
  }

  // Only role and content. The API key is not on the page, and a message
  // must not grow extra fields that could carry it.
  function persistable(list) {
    const out = [];
    for (const msg of list || []) {
      if (!msg || typeof msg.content !== "string") continue;
      if (msg.role !== "user" && msg.role !== "assistant" && msg.role !== "note")
        continue;
      out.push({ role: msg.role, content: msg.content });
    }
    return out.slice(-CHAT_STORE_LIMIT);
  }

  function persistTranscript() {
    if (!haveProject || !haveSession) return;
    const stored = persistable(messages);
    const key = storageKey();
    try {
      if (!stored.some(msg => msg.role === "user")) {
        localStorage.removeItem(key);
        return;
      }
      localStorage.setItem(key, JSON.stringify({ version: 1, messages: stored }));
    } catch (err) {
      try {
        localStorage.setItem(key, JSON.stringify({
          version: 1,
          messages: stored.slice(-20),
        }));
      } catch (err2) { /* the browser refused the write */ }
    }
  }

  function readTranscript() {
    try {
      const raw = localStorage.getItem(storageKey());
      if (!raw) return null;
      const data = JSON.parse(raw);
      if (!data || !Array.isArray(data.messages)) return null;
      return persistable(data.messages);
    } catch (err) {
      return null;
    }
  }

  function showTranscript() {
    const stored = readTranscript();
    messages = stored && stored.length ? stored : openingMessages.slice();
    renderMessages();
    updateInputState();
  }

  function showOpening() {
    messages = openingMessages.slice();
    renderMessages();
    updateInputState();
  }

  // The opening message depends on the open project's activity state.
  // A stored transcript wins. Otherwise ask the server again, so an empty
  // project starts on the context diagram even when the previous project
  // was already further along.
  function refreshOpening(forProject) {
    const ticket = ++openingTicket;
    fetch("/api/session").then(async (res) => {
      if (ticket !== openingTicket || projectId !== forProject) return;
      if (!res.ok) return;
      const data = await res.json();
      if (ticket !== openingTicket || projectId !== forProject) return;
      if (messages.some(msg => msg && msg.role === "user")) return;
      openingMessages = persistable(data.messages || []);
      if (data.user) userLogin = data.user;
      showOpening();
    }).catch(() => { /* keep the opening already on screen */ });
  }

  // The viewer calls this when the open project is known, and again when
  // the user switches project. Each project has its own transcript.
  window.assistantSetProject = function(id) {
    const next = id || "model";
    if (haveProject && next === projectId) return;
    if (haveProject && haveSession) persistTranscript();
    projectId = next;
    haveProject = true;
    if (!haveSession) return;
    const stored = readTranscript();
    if (stored && stored.length) {
      messages = stored;
      renderMessages();
      updateInputState();
      return;
    }
    showOpening();
    refreshOpening(next);
  };

  function transcriptForServer() {
    const out = [];
    for (const msg of messages) {
      if (!msg || typeof msg.content !== "string") continue;
      if (msg.role === "user" || msg.role === "assistant") {
        out.push({ role: msg.role, content: msg.content });
      } else if (msg.role === "note" && out.length
          && out[out.length - 1].role === "assistant") {
        const extra = "\n(" + msg.content + ")";
        const prev = out[out.length - 1].content;
        if ((prev + extra).length <= CHAT_CHARS) {
          out[out.length - 1] = { role: "assistant", content: prev + extra };
        }
      }
    }
    return out.slice(-CHAT_TURNS);
  }

  function newConversation() {
    if (!haveSession || isLoading) return;
    if (messages.some(msg => msg.role === "user")
        && !window.confirm("Start a new conversation? This one will be cleared."))
      return;
    messages = openingMessages.slice();
    try { localStorage.removeItem(storageKey()); } catch (err) { /* ignore */ }
    renderMessages();
    updateInputState();
    refreshOpening(projectId);
    if ($input && isConfigured) $input.focus();
  }

  function togglePanel() {
    isOpen = !isOpen;
    $panel.classList.toggle("open", isOpen);
    document.body.classList.toggle("assistant-open", isOpen);
    $toggle.textContent = isOpen ? "Close" : "Chat";
    $toggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
    if (isOpen && $input && !isLoading && isConfigured) {
      setTimeout(() => $input.focus(), 280);
    }
  }

  function showSuggestions() {
    const onlyGreeting = messages.length === 1 && messages[0].role === "assistant";
    if (!onlyGreeting || isLoading) return;
    const $row = document.createElement("div");
    $row.className = "assistant-suggestions";
    for (const prompt of suggestionList()) {
      const $btn = document.createElement("button");
      $btn.type = "button";
      $btn.className = "assistant-suggestion";
      $btn.textContent = prompt;
      $btn.addEventListener("click", () => sendMessage(prompt));
      $row.appendChild($btn);
    }
    $messages.appendChild($row);
  }

  function renderMessages() {
    $messages.innerHTML = "";

    if (!isConfigured) {
      const $disabled = document.createElement("div");
      $disabled.className = "assistant-disabled";
      $disabled.innerHTML = "<strong>Assistant unavailable</strong><p></p>";
      $disabled.querySelector("p").textContent = configMessage ||
        "Set ASSISTANT_BASE_URL and ASSISTANT_MODEL, then restart the explorer.";
      $messages.appendChild($disabled);
      return;
    }

    if (!messages.length) {
      const $empty = document.createElement("div");
      $empty.className = "assistant-empty-state";
      $empty.innerHTML = "<h4>Ask about this model</h4><p>Add a person, check a requirement, or ask what is already in the diagram.</p>";
      $messages.appendChild($empty);
      return;
    }

    messages.forEach(msg => {
      const $msg = document.createElement("div");
      $msg.className = "assistant-message " + msg.role;
      if (msg.role === "assistant" || msg.role === "note") {
        $msg.innerHTML = renderMarkdown(msg.content);
      } else {
        $msg.textContent = msg.content;
      }
      $messages.appendChild($msg);
    });

    showSuggestions();

    if (isLoading) {
      const $loading = document.createElement("div");
      $loading.className = "assistant-loading";
      $loading.textContent = "Thinking";
      $messages.appendChild($loading);
    }

    $messages.scrollTop = $messages.scrollHeight;
  }

  function updateInputState() {
    const locked = isLoading || !isConfigured;
    if ($send) $send.disabled = locked;
    if ($input) {
      $input.disabled = locked;
      $input.placeholder = isLoading ? "Assistant is thinking…" : "Ask about the model";
    }
  }

  async function sendMessage(textOverride) {
    if (isLoading || !isConfigured) return;
    const text = (textOverride != null ? String(textOverride) : $input.value).trim();
    if (!text) return;

    messages.push({ role: "user", content: text });
    if ($input) {
      $input.value = "";
      $input.style.height = "auto";
    }
    isLoading = true;
    updateInputState();
    renderMessages();

    let changed = false;
    let focusView = "";
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: transcriptForServer() })
      });
      const raw = await res.text();
      let data = null;
      try { data = JSON.parse(raw); } catch (err) { data = null; }

      if (data && data.switchedProject && typeof leaveProject === "function") {
        leaveProject();
        return;
      }
      if (!res.ok || !data) {
        const message = (data && data.error) ||
          ("The assistant could not reply (" + res.status + ").");
        messages.push({ role: "error", content: message });
      } else if (data.error) {
        messages.push({ role: "error", content: data.error });
      } else {
        const notes = data.notes || [];
        messages = data.messages || messages;
        notes.forEach(note => messages.push({ role: "note", content: note }));
        focusView = typeof data.view === "string" ? data.view : "";
        changed = !!focusView || notes.some(note => /model|sysml/i.test(note));
      }
    } catch (err) {
      messages.push({ role: "error", content: "Network error: " + (err.message || "request failed") });
    } finally {
      // Clear the thinking state before drawing, or the spinner stays
      // under the reply forever.
      isLoading = false;
      updateInputState();
      renderMessages();
      persistTranscript();
      if ($input && isConfigured) $input.focus();
    }

    if (changed && typeof refreshAfterAssistantEdit === "function") {
      try {
        await refreshAfterAssistantEdit(focusView);
      } catch (err) {
        console.error("Diagram refresh failed:", err);
      }
    }
  }

  async function initSession() {
    try {
      const res = await fetch("/api/session");
      if (!res.ok) {
        isConfigured = false;
        if (res.status === 401) configMessage = "Sign in to use the assistant.";
        else if (res.status === 503) configMessage = "The assistant module is not available on this server.";
        else configMessage = "The assistant could not start (" + res.status + ").";
        renderMessages();
        updateInputState();
        return;
      }
      const data = await res.json();
      userLogin = data.user || "";
      openingMessages = persistable(data.messages || []);
      isConfigured = data.configured !== false;
      configMessage = data.configMessage || "";
      if (!isConfigured && !configMessage) {
        configMessage = "Set ASSISTANT_BASE_URL and ASSISTANT_MODEL, then restart the explorer.";
      }
      haveSession = true;
      if (!haveProject) {
        const fromUrl = new URLSearchParams(location.search).get("project");
        assistantSetProject(fromUrl || "model");
      } else {
        showTranscript();
      }
    } catch (err) {
      isConfigured = false;
      configMessage = "Could not reach the assistant.";
      renderMessages();
      updateInputState();
    }
  }

  if ($toggle) $toggle.addEventListener("click", togglePanel);
  if ($close) $close.addEventListener("click", togglePanel);
  if ($newChat) $newChat.addEventListener("click", newConversation);
  window.addEventListener("pagehide", persistTranscript);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") persistTranscript();
  });
  if ($send) $send.addEventListener("click", () => sendMessage());
  if ($input) {
    $input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
      }
    });
    $input.addEventListener("input", () => {
      $input.style.height = "auto";
      $input.style.height = Math.min($input.scrollHeight, 140) + "px";
    });
  }

  initSession();
})();
