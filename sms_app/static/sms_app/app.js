// Live preview, character counter and status updates.
// The app still works without this file; every rule is checked again in Django.

const GSM_BASIC = new Set('@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !"#¤%&\'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà');
const GSM_EXTENDED = new Set('^{}\\[~]|€');

// Same rule as sms_text.py.
function countParts(text) {
  if (!text) return 0;
  const chars = [...text];
  const plain = chars.every((c) => GSM_BASIC.has(c) || GSM_EXTENDED.has(c));
  const units = plain
    ? chars.length + chars.filter((c) => GSM_EXTENDED.has(c)).length
    : text.length;
  const [single, joined] = plain ? [160, 153] : [70, 67];
  return units <= single ? 1 : Math.ceil(units / joined);
}

// Shrink the words on a jeepney signboard until they fit.
function fitSign(text) {
  text.removeAttribute('style');
  const width = text.getComputedTextLength();
  const room = Number(text.dataset.fit);
  if (width > room) text.style.fontSize = `${(25 * room) / width}px`;
}

function setUpCompose(form) {
  const to = form.elements.recipient;
  const message = form.elements.message;
  const counter = form.querySelector('[data-counter]');
  const max = Number(message.dataset.maxLength);
  const show = (name) => document.querySelector(`[data-preview-${name}]`);

  const names = {};
  document.querySelectorAll('#saved-contacts option').forEach((option) => {
    names[option.value] = option.textContent;
  });

  function update() {
    const text = message.value.trim();
    const length = [...text].length;
    const parts = countParts(text);
    const number = to.value.trim();
    const name = names[number];

    counter.textContent = length > max
      ? `${length} of ${max} characters. Remove ${length - max} to send.`
      : `${length} of ${max} characters`;
    counter.classList.toggle('over', length > max);

    show('to').textContent = name || number || 'Where to?';
    fitSign(show('to'));
    show('text').textContent = text || 'Your message rides here';
    show('bubble').classList.toggle('empty', !text);
    show('parts').textContent = parts ? `Uses ${parts} SMS` : '';
  }

  form.querySelectorAll('[data-fill]').forEach((chip) => {
    chip.addEventListener('click', () => {
      to.value = chip.dataset.fill;
      clearError(to);
      update();
      message.focus();
    });
  });

  // Stops a double click from sending twice.
  const button = form.querySelector('[type=submit]');
  form.addEventListener('submit', (event) => {
    button.disabled = true;
    button.textContent = 'Sending…';
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (still || !to.value.trim() || !message.value.trim()) return;
    // Let the jeepney drive off first, then submit the form.
    event.preventDefault();
    document.body.classList.add('driving');
    setTimeout(() => form.submit(), 750);
  });
  // Re-enable the button when the browser's Back button restores the page.
  window.addEventListener('pageshow', () => {
    button.disabled = false;
    button.textContent = 'Send SMS';
    document.body.classList.remove('driving');
    update();
  });

  form.addEventListener('input', update);
  update();
}

// Ask for the latest status every 4 seconds, for up to a minute.
function trackStatus(section) {
  const token = section.querySelector('[name=csrfmiddlewaretoken]').value;
  let checksLeft = 15;

  async function check() {
    try {
      const response = await fetch(section.dataset.track, {
        method: 'POST',
        headers: { 'X-CSRFToken': token, Accept: 'application/json' },
      });
      if (!response.ok) return;
      const { status, problem } = await response.json();
      if (status !== section.dataset.status) {
        window.location.reload();
        return;
      }
      if (problem) return; // The Check status button shows the reason.
    } catch {
      return;
    }
    checksLeft -= 1;
    if (checksLeft > 0) setTimeout(check, 4000);
  }
  setTimeout(check, 4000);
}

// Hide a field's error as soon as the person starts fixing it.
function clearError(input) {
  const field = input.closest('.has-error');
  if (!field) return;
  field.classList.remove('has-error');
  field.querySelector('.error').remove();
  input.removeAttribute('aria-invalid');
  input.removeAttribute('aria-describedby');
}

document.addEventListener('input', (event) => clearError(event.target));

document.fonts.ready.then(() => document.querySelectorAll('[data-fit]').forEach(fitSign));

const composeForm = document.querySelector('[data-compose]');
if (composeForm) setUpCompose(composeForm);

const tracked = document.querySelector('[data-track]');
if (tracked) trackStatus(tracked);

document.querySelectorAll('[data-confirm]').forEach((form) => {
  form.addEventListener('submit', (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});
