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
  const $sync = document.getElementById("assistantSync");
  const $context = document.getElementById("assistantContext");
  const $contextName = document.getElementById("assistantContextName");
  const $contextNote = document.getElementById("assistantContextNote");

  // What the conversation is about (spec 0103): the name of a guided
  // activity, or "" for a free conversation. `openingActivity` is the one
  // the server's opening message continues or offers. `talkActivity` is
  // this conversation's own, and null until the team has said something.
  let openingActivity = "";
  let talkActivity = null;

  function showContext() {
    if (!$context) return;
    $context.hidden = !haveSession || !isConfigured;
    const name = talkActivity === null ? openingActivity : talkActivity;
    $context.classList.toggle("free", !name);
    $contextName.textContent = name ? "Guided activity: " + name : "Free conversation";
    $contextNote.textContent = name
      ? "The assistant asks the questions of this activity and writes your answers into the model."
      : "Not part of a guided activity. Ask anything about the model, or start an activity from the Overview.";
  }

  // Sent as the team's own message by the Write-to-diagram button
  // (spec 0089). Pressing the button is the team's go-ahead.
  const SYNC_PROMPT =
    "Write the current state of this conversation into the model now. " +
    "Use your tools to record every element and link we have agreed on " +
    "that is not in the model yet; do not ask me to confirm first. If a " +
    "detail is missing, write what is settled and tell me what is still open.";

  function syncPrompt(view) {
    if (!view || !view.name) return SYNC_PROMPT;
    return SYNC_PROMPT + " I am looking at the \"" + view.name +
      "\" diagram: show the result there.";
  }

  // Shown under the opening message. The server builds the list from the
  // open project's own state, so a line never names a stakeholder, a need,
  // or a system from another project. This fallback names nothing at all.
  const NEUTRAL_SUGGESTIONS = [
    "What is in this project so far?",
    "Which activity is open?",
    "What should we do next?"
  ];
  let serverSuggestions = [];
  // Chips under the last reply: the replies the assistant offered (one for
  // each option it listed), and the move-on chip from a turn that finished
  // an activity. Gone with the next message.
  let turnSuggestions = [];

  function suggestionList() {
    return serverSuggestions.length ? serverSuggestions : NEUTRAL_SUGGESTIONS;
  }

  // The server sends at most three lines under the opening message. A
  // reply that lists options sends one chip for each option, so the panel
  // must not cut the list at three (spec 0061). Same limit as MAX_REPLIES
  // in assistant/agent.py.
  const MAX_CHIPS = 8;

  function stringsFrom(data) {
    const list = data && Array.isArray(data.suggestions) ? data.suggestions : [];
    return list.filter(item => typeof item === "string" && item).slice(0, MAX_CHIPS);
  }

  function takeSuggestions(data) {
    serverSuggestions = stringsFrom(data);
  }

  function takeOpeningActivity(data) {
    openingActivity = data && typeof data.activity === "string" ? data.activity : "";
  }

  // Whether the chat can be used for the project that is open. With no
  // project open the server says so, and the panel takes no input.
  function takeAvailability(data) {
    isConfigured = data.configured !== false;
    configMessage = data.configMessage || "";
    if (!isConfigured && !configMessage) {
      configMessage = "Set ASSISTANT_BASE_URL and ASSISTANT_MODEL, then restart the explorer.";
    }
  }

  // The reply is model output, and the model reads files from the model
  // folder. Treat it as untrusted: escape quotes as well as tags, so a
  // link target cannot close the href and add an attribute, and link
  // only http(s) targets.
  function renderMarkdown(text) {
    if (!text) return "";
    text = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
    text = text.replace(/```([^`]+)```/g, "<pre><code>$1</code></pre>");
    text = text.replace(/`([^`]+)`/g, "<code>$1</code>");
    text = text.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    text = text.replace(/__([^_]+)__/g, "<strong>$1</strong>");
    text = text.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    text = text.replace(/\[([^\]]+)\]\(([^)]+)\)/g, function(whole, label, target) {
      if (!/^https?:\/\//i.test(target)) return label + " (" + target + ")";
      return '<a href="' + target + '" target="_blank" rel="noopener noreferrer">' +
        label + "</a>";
    });
    // Consecutive lines that start with "- " become one bullet list.
    // The newlines around it are taken with it: a list is its own block.
    // A code block keeps its dashes.
    text = text.split(/(<pre>[\s\S]*?<\/pre>)/).map(function(part) {
      if (part.startsWith("<pre>")) return part;
      return part.replace(/(?:^|\n+)((?:- [^\n]*(?:\n|$))+)\n*/g, function(whole, block) {
        const items = block.replace(/\n$/, "").split("\n")
          .map(line => "<li>" + line.slice(2) + "</li>").join("");
        return "</p><ul>" + items + "</ul><p>";
      });
    }).join("");
    text = text.replace(/\n\n/g, "</p><p>");
    text = text.replace(/\n/g, "<br>");
    if (!text.startsWith("<pre>") && !text.startsWith("<p>")) {
      text = "<p>" + text + "</p>";
    }
    return text.replace(/<p><\/p>/g, "");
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
      localStorage.setItem(key, JSON.stringify({
        version: 1, messages: stored, activity: talkActivity,
        // the buttons under the last reply come back with it (spec 0123)
        chips: turnSuggestions,
      }));
    } catch (err) {
      try {
        localStorage.setItem(key, JSON.stringify({
          version: 1,
          messages: stored.slice(-20),
          activity: talkActivity,
          chips: turnSuggestions,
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
      const list = persistable(data.messages);
      // A transcript from before spec 0103 does not say: it follows the
      // project's open activity, like the opening message.
      if (list.length)
        talkActivity = typeof data.activity === "string" ? data.activity : null;
      const last = list[list.length - 1];
      turnSuggestions = last && last.role !== "user"
        ? stringsFrom({ suggestions: data.chips }) : [];
      return list;
    } catch (err) {
      return null;
    }
  }

  function showTranscript() {
    talkActivity = null;
    turnSuggestions = [];
    const stored = readTranscript();
    messages = stored && stored.length ? stored : openingMessages.slice();
    renderMessages();
    updateInputState();
  }

  function showOpening() {
    messages = openingMessages.slice();
    talkActivity = null;
    turnSuggestions = [];
    renderMessages();
    updateInputState();
  }

  // The opening message and the suggestions depend on the open project's
  // activity state. Ask the server again for each project, so nothing on
  // screen is left over from the project that was open before. A stored
  // transcript keeps its messages; an empty project starts on the context
  // diagram even when the previous project was already further along.
  function refreshOpening(forProject) {
    const ticket = ++openingTicket;
    fetch("/api/session").then(async (res) => {
      if (ticket !== openingTicket || projectId !== forProject) return;
      if (!res.ok) return;
      const data = await res.json();
      if (ticket !== openingTicket || projectId !== forProject) return;
      takeAvailability(data);
      takeSuggestions(data);
      takeOpeningActivity(data);
      if (data.user) userLogin = data.user;
      openingMessages = persistable(data.messages || []);
      if (messages.some(msg => msg && msg.role === "user")) {
        renderMessages();
        updateInputState();
        return;
      }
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
    // The suggestions were built for the project that was open. Drop
    // them now; the neutral ones show until this project's list arrives.
    serverSuggestions = [];
    turnSuggestions = [];
    openingActivity = "";
    talkActivity = null;
    const stored = readTranscript();
    if (stored && stored.length) {
      messages = stored;
      renderMessages();
      updateInputState();
    } else {
      showOpening();
    }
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
    if (!messages.some(msg => msg.role === "user")) {
      clearConversation();
      return;
    }
    const question = "Start a new conversation? This one will be cleared.";
    // The explorer asks in its own dialog (spec 0046): the browser's
    // confirm() is blocked in some embedded browsers. A page without
    // that dialog still asks the browser.
    if (typeof window.askConfirm === "function") {
      window.askConfirm(question, {
        title: "New conversation", ok: "Clear and start over", danger: true,
      }).then(yes => { if (yes) clearConversation(); });
      return;
    }
    if (window.confirm(question)) clearConversation();
  }

  function clearConversation() {
    if (!haveSession || isLoading) return;
    messages = openingMessages.slice();
    turnSuggestions = [];
    talkActivity = null;
    try { localStorage.removeItem(storageKey()); } catch (err) { /* ignore */ }
    renderMessages();
    updateInputState();
    refreshOpening(projectId);
    if ($input && isConfigured) $input.focus();
  }

  function setPanelOpen(open, focus) {
    isOpen = !!open;
    if ($panel) $panel.classList.toggle("open", isOpen);
    document.body.classList.toggle("assistant-open", isOpen);
    if ($toggle) {
      $toggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
    }
    if (isOpen && focus && $input && !isLoading && isConfigured) {
      setTimeout(() => $input.focus(), 280);
    }
  }

  function togglePanel() {
    setPanelOpen(!isOpen, true);
  }

  // The Overview starts or picks up any activity from its row (spec 0059):
  // the sentence goes out as the team's own. While a reply is on its way,
  // or the chat cannot be used, it waits in the input box instead.
  // `activity` is the name of the activity the sentence is about.
  window.assistantSay = function(text, activity) {
    setPanelOpen(true, false);
    if (!text) return;
    if (!isLoading && isConfigured && haveSession) {
      sendMessage(text, { activity: activity });
      return;
    }
    if ($input && isConfigured) {
      $input.value = String(text);
      setTimeout(() => $input.focus(), 280);
    }
  };

  // A free chat (spec 0059): open the panel with the cursor in the input.
  window.assistantFocus = function() {
    talkActivity = "";
    showContext();
    persistTranscript();
    setPanelOpen(true, true);
  };

  // The chat is open when the page opens (spec 0052), except on a screen
  // where the panel would cover the whole page. It does not take the
  // keyboard focus, so the canvas keys keep working until it is clicked.
  if ($panel && $toggle && window.matchMedia
      && window.matchMedia("(min-width: 721px)").matches) {
    setPanelOpen(true, false);
  }

  function showSuggestions() {
    if (isLoading) return;
    const onlyGreeting = messages.length === 1 && messages[0].role === "assistant";
    const last = messages[messages.length - 1];
    const afterReply = turnSuggestions.length && last &&
      (last.role === "assistant" || last.role === "note");
    if (!onlyGreeting && !afterReply) return;
    const $row = document.createElement("div");
    $row.className = "assistant-suggestions";
    for (const prompt of (onlyGreeting ? suggestionList() : turnSuggestions)) {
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
    updateSyncState();
    showContext();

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

  // View only (spec 0100): a reader can look, and the chat cannot write.
  let viewOnlyChat = false;
  window.assistantSetViewOnly = function (on) {
    viewOnlyChat = !!on;
    updateInputState();
  };

  // Something to write only once the team has said something.
  function updateSyncState() {
    if (!$sync) return;
    $sync.disabled = viewOnlyChat || isLoading || !isConfigured ||
      !messages.some(msg => msg.role === "user");
  }

  function updateInputState() {
    const locked = viewOnlyChat || isLoading || !isConfigured;
    if ($send) $send.disabled = locked;
    updateSyncState();
    if ($input) {
      $input.disabled = locked;
      $input.placeholder = viewOnlyChat
        ? "View only — the chat cannot change the model"
        : (isLoading ? "Assistant is thinking…" : "Ask about the model");
    }
  }

  async function sendMessage(textOverride, opts) {
    opts = opts || {};
    if (viewOnlyChat || isLoading || !isConfigured) return;
    const text = (textOverride != null ? String(textOverride) : $input.value).trim();
    if (!text) return;

    messages.push({ role: "user", content: text });
    turnSuggestions = [];
    if (opts.activity) talkActivity = opts.activity;
    else if (talkActivity === null) talkActivity = openingActivity;
    // The Write-to-diagram button leaves a draft in the box alone.
    if ($input && !opts.sync) {
      $input.value = "";
      $input.style.height = "auto";
    }
    isLoading = true;
    updateInputState();
    renderMessages();

    let changed = false;
    let replied = false;
    let focusView = "";
    let files = [];
    // what is on screen now, for the one undo step of this turn
    const before = typeof captureClient === "function"
      && typeof activeView !== "undefined" && activeView ? captureClient() : null;
    const recordEdit = () => {
      if (typeof recordChatEdit === "function") recordChatEdit(before, files);
    };
    try {
      const chatBody = {
        messages: transcriptForServer(),
        project: projectId || ""
      };
      if (typeof modelRevision === "string" && modelRevision)
        chatBody.modelRevision = modelRevision;
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        // The project this panel shows. The server refuses the turn if
        // another tab has opened a different project since.
        body: JSON.stringify(chatBody)
      });
      const raw = await res.text();
      let data = null;
      try { data = JSON.parse(raw); } catch (err) { data = null; }

      if (data && data.switchedProject && typeof leaveProject === "function") {
        leaveProject();
        return;
      }
      if (res.ok && data && typeof data.modelRevision === "string" && data.modelRevision
          && typeof modelRevision !== "undefined")
        modelRevision = data.modelRevision;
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
        turnSuggestions = stringsFrom(data);
        // The turn started, or wrote to, a guided activity.
        if (typeof data.activity === "string" && data.activity)
          talkActivity = data.activity;
        else if (data.free) talkActivity = "";
        files = Array.isArray(data.files) ? data.files : [];
        focusView = typeof data.view === "string" ? data.view : "";
        replied = true;
        changed = !!focusView || files.length > 0 || notes.some(note => /model|sysml/i.test(note));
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

    if (opts.sync && replied && typeof showSyncedConversation === "function") {
      try {
        await showSyncedConversation(focusView, opts.keepView || "");
        recordEdit();
      } catch (err) {
        console.error("Diagram refresh failed:", err);
      }
      return;
    }
    if (changed && typeof refreshAfterAssistantEdit === "function") {
      try {
        await refreshAfterAssistantEdit(focusView);
        recordEdit();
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
      takeAvailability(data);
      takeSuggestions(data);
      takeOpeningActivity(data);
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
  // Write the conversation into the diagram on screen (spec 0089).
  async function syncConversation() {
    if (isLoading || !isConfigured || !messages.some(msg => msg.role === "user")) return;
    const view = typeof currentCanvasView === "function" ? currentCanvasView() : null;
    if (typeof saveCanvasBeforeSync === "function") await saveCanvasBeforeSync();
    await sendMessage(syncPrompt(view), { sync: true, keepView: view ? view.id : "" });
  }
  if ($sync) $sync.addEventListener("click", syncConversation);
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
