const pages = [
  { name: "Home", file: "index.html", prompt: "Let’s start with Home. Tell me what you’d like to change in the wording, photos or layout." },
  { name: "Fountains", file: "fountains.html", prompt: "What would you like to update about the fountains, packages or gender-reveal section?" },
  { name: "Gallery", file: "gallery.html", prompt: "Tell me which photo you mean and what to do with it. The caption and what’s in the photo help us identify it." },
  { name: "Weddings", file: "weddings.html", prompt: "What should change on Weddings? Include the section and any wording you want us to use." },
  { name: "Corporate", file: "corporate.html", prompt: "What should change on Corporate? You can note wording, images or layout." },
  { name: "About Us", file: "about.html", prompt: "What should change on About Us? Tell me about the photo, the story or the layout." },
  { name: "How-To", file: "how-to.html", prompt: "Is there anything you want to clarify in the instructions or change in the video?" },
  { name: "FAQ", file: "faq.html", prompt: "Which answer needs an update? You can also suggest a new question." },
  { name: "Contact", file: "contact.html", prompt: "Any final changes for Contact? Click Update when you’re ready to review the whole list." },
];
const key = "cfh-preview-walkthrough-v1";
const empty = () => ({ page: 0, notes: pages.map(() => []), pending: pages.map(() => ""),
  questions: pages.map(() => []), requestId: crypto.randomUUID(), receipt: null });
function restore() {
  try {
    const draft = JSON.parse(localStorage.getItem(key));
    if (!draft || !Number.isInteger(draft.page) || !pages[draft.page]
      || !Array.isArray(draft.notes) || draft.notes.length !== pages.length
      || !Array.isArray(draft.pending) || draft.pending.length !== pages.length
      || !draft.notes.every(list => Array.isArray(list) && list.every(x => typeof x === "string"))
      || !draft.pending.every(x => typeof x === "string")) return empty();
    const initial = empty();
    const questionsAreValid = Array.isArray(draft.questions) && draft.questions.length === pages.length
      && draft.questions.every(list => Array.isArray(list)
        && list.every(entry => Number.isInteger(entry.after) && typeof entry.text === "string"));
    return { ...initial, ...draft, questions: questionsAreValid ? draft.questions : initial.questions,
      requestId: draft.requestId || initial.requestId };
  } catch { return empty(); }
}
let draft = restore();
const el = id => document.getElementById(id);
const message = el("message");
const log = el("messages");
const review = el("review");
let activeFrame = -1;
let editingIndex = -1;
const edit = el("edit-note");
const submit = el("submit");
const accessKey = "cfh-review-invite";
let invite = "";
try {
  const incoming = new URLSearchParams(location.hash.slice(1)).get("invite");
  invite = incoming || sessionStorage.getItem(accessKey) || "";
  if (incoming) {
    sessionStorage.setItem(accessKey, incoming);
    history.replaceState(null, "", location.pathname + location.search);
  }
} catch {
  // The draft and invite are still usable in memory for this session.
}

function save() {
  try {
    localStorage.setItem(key, JSON.stringify(draft));
    el("save-status").textContent = "Draft saved on this device.";
  } catch {
    el("save-status").textContent = "Draft is open for this session. Copy or download it before leaving.";
  }
}
function reply(note, page) {
  if (page.name === "Gallery" && !/\b(photo|image|caption|picture|#?\d+)\b/i.test(note)) {
    return "I added that to Gallery. Which photo does it refer to? A caption and a short description will help.";
  }
  if (/\b(make it better|fix it|change it|update the picture)\b/i.test(note)) {
    return "I added your note. Which part should change, and what would you like instead?";
  }
  return "Added to " + page.name + ". You can add another note or move on when you’re ready.";
}
function answer(question, page) {
  if (/\b(publish|go live|live website)\b/i.test(question)) {
    return "Update sends the list to the website team. They’ll prepare the changes on the preview for you to see.";
  }
  if (/\b(skip|next page|go back|previous page)\b/i.test(question)) {
    return "Use Next page to move on, even if you have no changes here. Use Back to return to the previous page.";
  }
  if (/\b(edit|delete|remove)\b.*\b(note|request|message)\b/i.test(question)) {
    return "Choose Edit note under the change you want to edit or remove.";
  }
  if (/\b(saved|save|resume|draft)\b/i.test(question)) {
    return "Your draft is saved in this browser as you go. Reopen the walkthrough on this device to resume.";
  }
  if (/\b(submit|send|update button|finished|when i.?m done)\b/i.test(question)) {
    return "On the last page, choose Update. Review your grouped notes, then choose Send update request.";
  }
  return page.prompt + " Include where it appears and what you’d like instead.";
}
function bubble(role, text) {
  const item = document.createElement("div");
  item.className = "bubble";
  item.dataset.role = role;
  item.textContent = text;
  log.append(item);
  return item;
}
function openEdit(index) {
  editingIndex = index;
  el("edit-text").value = draft.notes[draft.page][index];
  edit.showModal();
}
function renderNav() {
  const nav = el("pages");
  const selected = document.activeElement?.dataset.pageIndex;
  nav.replaceChildren();
  pages.forEach((page, index) => {
    const cell = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = page.name;
    button.dataset.pageIndex = index;
    if (draft.notes[index].length) {
      button.classList.add("has-notes");
      button.setAttribute("aria-label", page.name + ", has notes");
    }
    if (index === draft.page) button.setAttribute("aria-current", "step");
    button.addEventListener("click", () => go(index, true));
    cell.append(button);
    nav.append(cell);
  });
  if (selected !== undefined) nav.querySelector('[data-page-index="' + selected + '"]')?.focus();
}
function renderChat() {
  const page = pages[draft.page];
  const questions = draft.questions[draft.page];
  function renderQuestions(after) {
    questions.filter(entry => entry.after === after).forEach(({ text }) => {
      bubble("you", text);
      bubble("guide", answer(text, page));
    });
  }
  log.replaceChildren();
  bubble("guide", page.prompt);
  renderQuestions(0);
  draft.notes[draft.page].forEach((note, index) => {
    const item = bubble("you", note);
    if (!draft.receipt) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "edit-note";
      button.textContent = "Edit note";
      button.addEventListener("click", () => openEdit(index));
      item.append(button);
    }
    bubble("guide", reply(note, page));
    renderQuestions(index + 1);
  });
  log.scrollTop = log.scrollHeight;
}
function renderPage() {
  const page = pages[draft.page];
  const url = "../" + page.file;
  if (activeFrame !== draft.page) {
    const iframe = el("site-preview");
    iframe.src = url;
    iframe.title = page.name + " preview";
    activeFrame = draft.page;
  }
  el("open-page").href = url;
  el("page-name").textContent = page.name;
  el("progress").textContent = "Page " + (draft.page + 1) + " of " + pages.length + " · " + page.name;
  el("back").disabled = draft.page === 0;
  el("next").textContent = draft.page === pages.length - 1 ? "Update" : "Next page →";
  message.value = draft.pending[draft.page];
  message.disabled = Boolean(draft.receipt);
  el("add-message").disabled = Boolean(draft.receipt);
  renderNav();
  renderChat();
}
function addNote() {
  const note = message.value.trim();
  if (!note || draft.receipt) return false;
  if (/^(how|where|when|what|do i|will (this|my)|is (this|my)|can i)\b/i.test(note)
      && /\b(skip|next page|go back|previous page|edit note|delete.*note|remove.*note|saved|save|resume|draft|submit|send|update button|live website|go live|publish|finished)\b/i.test(note)) {
    draft.questions[draft.page].push({ after: draft.notes[draft.page].length, text: note });
  } else {
    draft.notes[draft.page].push(note);
  }
  draft.pending[draft.page] = "";
  message.value = "";
  save();
  return true;
}
function go(index, focusTab = false) {
  addNote();
  draft.page = index;
  save();
  renderPage();
  if (focusTab) el("pages").querySelector('[aria-current="step"]')?.focus();
}
function summary() {
  return pages.flatMap((page, index) => {
    const notes = draft.notes[index];
    return notes.length ? [page.name + "\n" + notes.map(note => "• " + note).join("\n")] : [];
  }).join("\n\n");
}
function renderSummary() {
  const text = summary();
  el("brief").textContent = text || "No changes have been added.";
  el("copy").disabled = !text;
  el("download").disabled = !text;
  submit.hidden = Boolean(draft.receipt);
  submit.disabled = !text || !invite;
  el("start-over").hidden = !draft.receipt;
  el("review-status").textContent = draft.receipt
    ? "Request sent to the website team. Reference " + draft.receipt + "."
    : invite ? "" : "Open the private review link to send these notes. You can still copy or download them here.";
}
message.addEventListener("input", () => {
  draft.pending[draft.page] = message.value;
  save();
});
el("chat-form").addEventListener("submit", event => {
  event.preventDefault();
  if (addNote()) {
    renderChat();
    renderNav();
  }
  message.focus();
});
el("back").addEventListener("click", () => go(draft.page - 1));
el("next").addEventListener("click", () => {
  if (draft.page < pages.length - 1) {
    go(draft.page + 1);
    return;
  }
  if (addNote()) {
    renderChat();
    renderNav();
  }
  renderSummary();
  review.showModal();
});
function finishEdit() {
  edit.close();
  editingIndex = -1;
  save();
  renderChat();
  renderNav();
  message.focus();
}
el("cancel-edit").addEventListener("click", () => edit.close());
el("edit-form").addEventListener("submit", event => {
  event.preventDefault();
  const value = el("edit-text").value.trim();
  if (!value || editingIndex < 0) return;
  draft.notes[draft.page][editingIndex] = value;
  finishEdit();
});
el("remove-note").addEventListener("click", () => {
  if (editingIndex < 0) return;
  draft.notes[draft.page].splice(editingIndex, 1);
  for (const entry of draft.questions[draft.page]) {
    if (entry.after > editingIndex) entry.after -= 1;
  }
  finishEdit();
});
el("close-review").addEventListener("click", () => review.close());
review.addEventListener("cancel", event => {
  if (el("close-review").disabled) event.preventDefault();
});
submit.addEventListener("click", async () => {
  submit.disabled = true;
  el("close-review").disabled = true;
  el("review-status").textContent = "Sending your update request…";
  try {
    const response = await fetch("/review/api/updates", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Review-Invite": invite },
      body: JSON.stringify({ requestId: draft.requestId, notes: draft.notes }),
      signal: AbortSignal.timeout(20000),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "The website team couldn’t receive it yet.");
    if (!/^STE-\d+$/.test(result.reference)) throw new Error("The receipt was incomplete. Try sending again.");
    draft.receipt = result.reference;
    save();
    renderPage();
    renderSummary();
  } catch (error) {
    el("review-status").textContent = (error.name === "TimeoutError"
      ? "Sending took longer than expected. Try again."
      : error.message) + " Your draft is still here.";
    submit.disabled = false;
  } finally {
    el("close-review").disabled = false;
  }
});
el("start-over").addEventListener("click", () => {
  draft = empty();
  save();
  renderPage();
  review.close();
});
el("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(summary());
    el("review-status").textContent = "Copied.";
  } catch {
    el("review-status").textContent = "Couldn’t copy. You can download the notes or select the text above.";
  }
});
el("download").addEventListener("click", () => {
  const file = new Blob(["Chocolate Fountain Heaven — website changes\n\n", summary(), "\n"], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = "chocolate-fountain-heaven-changes.txt";
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
});
renderPage();

