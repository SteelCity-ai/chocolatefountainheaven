/* Chocolate Fountain Heaven — direct inquiry submission.
   The page keeps working without this script (the form posts to the endpoint),
   but with it the visitor stays on the page and sees an inline result. */
(function () {
  'use strict';

  var form = document.querySelector('form[data-inquiry]');
  if (!form) return;

  var statusEl = form.querySelector('[data-form-status]');
  var button = form.querySelector('button[type="submit"]');
  var buttonLabel = button ? button.textContent : '';
  var submissionId = newId();

  function newId() {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      return window.crypto.randomUUID();
    }
    // Fallback for older browsers. The server also dedupes identical content.
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
      var r = Math.random() * 16 | 0;
      var v = c === 'x' ? r : (r & 0x3 | 0x8);
      return v.toString(16);
    });
  }

  function setStatus(message, state) {
    if (!statusEl) return;
    statusEl.textContent = message;
    if (state) statusEl.setAttribute('data-state', state);
    else statusEl.removeAttribute('data-state');
  }

  function setBusy(busy) {
    form.setAttribute('aria-busy', busy ? 'true' : 'false');
    if (!button) return;
    button.disabled = busy;
    button.textContent = busy ? 'Sending…' : buttonLabel;
  }

  function collect() {
    var data = {
      form: form.getAttribute('data-form-name') || 'website',
      submissionId: submissionId
    };
    new FormData(form).forEach(function (value, key) {
      if (typeof value === 'string') data[key] = value;
    });
    return data;
  }

  function messageFor(status) {
    if (status === 400) {
      return 'Please check the form fields and try again.';
    }
    if (status === 413) {
      return 'Your message is too long. Shorten it and try again.';
    }
    if (status === 429) {
      return 'Too many attempts just now. Please wait a few minutes, or call 724-339-9658.';
    }
    return 'We could not send your inquiry just now. Please try again, or call 724-339-9658.';
  }

  form.addEventListener('submit', function (event) {
    event.preventDefault();
    if (form.getAttribute('aria-busy') === 'true') return;

    if (typeof form.reportValidity === 'function' && !form.reportValidity()) {
      setStatus('Please check the required fields and try again.', 'error');
      return;
    }

    setBusy(true);
    setStatus('Sending your inquiry…', '');

    fetch('/api/inquiry', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CFH-Inquiry': '1'
      },
      body: JSON.stringify(collect())
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (body) {
        return { status: response.status, body: body };
      });
    }).then(function (result) {
      if (result.status === 200 && result.body && result.body.accepted) {
        submissionId = newId();
        form.reset();
        setStatus(result.body.preview
          ? 'Thank you — this preview accepted the inquiry. No email was sent.'
          : 'Thank you — your inquiry was sent. We will reply to the email you gave us.', 'success');
      } else {
        setStatus(messageFor(result.status), 'error');
      }
    }).catch(function () {
      setStatus(messageFor(0), 'error');
    }).then(function () {
      setBusy(false);
    });
  });
})();
