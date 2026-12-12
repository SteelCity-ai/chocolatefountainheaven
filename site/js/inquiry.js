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
  var lastSubmission = null;
  var retryButton = null;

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

  function ensureRetryButton() {
    if (retryButton || !statusEl) return retryButton;
    retryButton = document.createElement('button');
    retryButton.type = 'button';
    retryButton.className = 'btn btn--ghost form__retry';
    retryButton.textContent = 'Retry receipt';
    retryButton.hidden = true;
    retryButton.addEventListener('click', retryReceipt);
    statusEl.insertAdjacentElement('afterend', retryButton);
    return retryButton;
  }

  function showRetry(show) {
    var control = ensureRetryButton();
    if (control) control.hidden = !show;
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

  function acceptedMessage(body) {
    if (body.receipt) {
      return body.preview
        ? 'Thank you — this preview accepted the inquiry and simulated a receipt to your email.'
        : 'Thank you — your inquiry was sent. A receipt was sent to your email.';
    }
    if (body.receiptReason === 'delivery_failed') {
      return body.preview
        ? 'The preview accepted the inquiry, but the simulated receipt failed.'
        : 'Your inquiry was received, but the receipt email could not be sent.';
    }
    return 'Your inquiry was received. A receipt email was not sent.';
  }

  function applyResult(result) {
    var body = result.body || {};
    if (result.status === 200 && body.accepted) {
      lastSubmission = body.submissionId || lastSubmission;
      setStatus(acceptedMessage(body), body.receipt ? 'success' : 'warning');
      showRetry(!body.receipt && body.receiptReason === 'delivery_failed');
      return true;
    }
    setStatus(messageFor(result.status), 'error');
    showRetry(false);
    return false;
  }

  function post(body) {
    return fetch('/api/inquiry', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CFH-Inquiry': '1'
      },
      body: JSON.stringify(body)
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (payload) {
        return { status: response.status, body: payload };
      });
    });
  }

  function retryReceipt() {
    if (!lastSubmission || !retryButton) return;
    retryButton.disabled = true;
    setStatus('Retrying the receipt…', '');
    post({ submissionId: lastSubmission, retryReceipt: true }).then(function (result) {
      var body = result.body || {};
      if (result.status === 200 && body.accepted) {
        setStatus(acceptedMessage(body), body.receipt ? 'success' : 'warning');
        showRetry(!body.receipt && body.receiptReason === 'delivery_failed');
      } else {
        setStatus('The receipt still could not be sent. The inquiry was received.', 'warning');
      }
    }).catch(function () {
      setStatus('The receipt still could not be sent. The inquiry was received.', 'warning');
    }).then(function () {
      if (retryButton) retryButton.disabled = false;
    });
  }

  form.addEventListener('submit', function (event) {
    event.preventDefault();
    if (form.getAttribute('aria-busy') === 'true') return;

    if (typeof form.reportValidity === 'function' && !form.reportValidity()) {
      setStatus('Please check the required fields and try again.', 'error');
      return;
    }

    showRetry(false);
    setBusy(true);
    setStatus('Sending your inquiry…', '');

    post(collect()).then(function (result) {
      var accepted = applyResult(result);
      if (accepted && result.body && result.body.accepted) {
        submissionId = newId();
        form.reset();
      }
    }).catch(function () {
      setStatus(messageFor(0), 'error');
      showRetry(false);
    }).then(function () {
      setBusy(false);
    });
  });
})();
