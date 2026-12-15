const SESSION_KEY = "sukoon_desk_session";

let sessionId = localStorage.getItem(SESSION_KEY);
if (!sessionId) {
  sessionId = crypto.randomUUID();
  localStorage.setItem(SESSION_KEY, sessionId);
}

const loginSection = document.getElementById("login");
const chatSection = document.getElementById("chat");
const loginForm = document.getElementById("login-form");
const phoneInput = document.getElementById("phone");
const loginStatus = document.getElementById("login-status");
const who = document.getElementById("who");
const messages = document.getElementById("messages");
const chatForm = document.getElementById("chat-form");
const textInput = document.getElementById("text");
const signOut = document.getElementById("sign-out");

function addBubble(kind, text) {
  const bubble = document.createElement("div");
  bubble.className = `bubble ${kind}`;
  bubble.textContent = text;
  messages.appendChild(bubble);
  messages.scrollTop = messages.scrollHeight;
  return bubble;
}

function addNotice(text) {
  const notice = document.createElement("div");
  notice.className = "notice";
  notice.textContent = text;
  messages.appendChild(notice);
  messages.scrollTop = messages.scrollHeight;
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  loginStatus.textContent = "Checking...";
  try {
    const response = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, phone: phoneInput.value }),
    });
    const data = await response.json();
    if (!data.ok) {
      loginStatus.textContent = data.message;
      return;
    }
    who.textContent = `Signed in as ${data.name}`;
    loginSection.classList.add("hidden");
    chatSection.classList.remove("hidden");
    textInput.focus();
  } catch (error) {
    loginStatus.textContent = "Could not reach the desk. Please try again.";
  }
});

signOut.addEventListener("click", () => {
  localStorage.removeItem(SESSION_KEY);
  window.location.reload();
});

function appendToken(bubble, text) {
  bubble.textContent += text;
  messages.scrollTop = messages.scrollHeight;
}

async function readEvents(response, onEvent) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop();
    for (const block of blocks) {
      const line = block.trim();
      if (!line.startsWith("data: ")) continue;
      const payload = line.slice(6);
      if (payload === "[DONE]") return;
      onEvent(JSON.parse(payload));
    }
  }
}

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = textInput.value.trim();
  if (!text) return;

  textInput.value = "";
  textInput.disabled = true;
  addBubble("user", text);
  let answer = null;

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, message: text }),
    });
    if (!response.ok) {
      addNotice("Please sign in again.");
      chatSection.classList.add("hidden");
      loginSection.classList.remove("hidden");
      return;
    }
    const decoder = new TextDecoder();
    await readEvents(response, (event) => {
      if (event.token) {
        if (!answer) answer = addBubble("desk", "");
        appendToken(answer, event.token);
      }
      if (event.notice) {
        if (!answer) answer = addBubble("desk", "");
        const note = document.createElement("div");
        note.className = "notice";
        note.textContent = event.notice;
        answer.appendChild(note);
      }
    });
  } catch (error) {
    addNotice("The desk could not answer. Please try again.");
  } finally {
    textInput.disabled = false;
    textInput.focus();
  }
});
