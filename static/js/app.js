// shared by all parts of the page: signing out, switching between Home / AI Assistant /
// Explorer / Campus Navigator, and start-up.

// Views: Home, AI Assistant, Explorer, Campus Navigator
// The address bar follows the view, so refreshing the page stays where you were
let currentView = 'homeView';

function showView(viewId){
  currentView = viewId;
  document.querySelectorAll('.side-link[data-view]').forEach(b => {
    const on = b.dataset.view === viewId;
    b.classList.toggle('active', on);
    if(on) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
  });
  // the menu on the left (and its open/close button) only appears inside a feature
  document.body.classList.toggle('on-home', viewId === 'homeView');
  document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.id === viewId));
  if(viewId === 'chatView'){
    setChatInUrl(currentChatId);
    const chatName = document.getElementById('chatTitle').textContent;
    document.title = (chatName && chatName !== 'New chat' ? chatName + ' · ' : 'AI Assistant · ')
                     + 'UNIZULU Campus AI Assistant';
    document.getElementById('chatInput').focus();
  } else if(viewId === 'exploreView'){
    // the Explorer keeps its own address (/#explore/...) and draws the page it names
    if(!window.location.hash.startsWith('#explore')) history.replaceState(null, '', explorerLastAddress());
    document.title = 'Explorer · UNIZULU Campus AI Assistant';
    onExplorerShown();
  } else if(viewId === 'navView'){
    onNavigatorShown();
    history.replaceState(null, '', '/#navigate');
    document.title = 'Campus Navigator · UNIZULU Campus AI Assistant';
  } else {
    history.replaceState(null, '', '/');
    document.title = 'UNIZULU Campus AI Assistant';
  }
  window.scrollTo(0, 0);
}

document.querySelectorAll('.side-link[data-view]').forEach(btn=>{
  btn.addEventListener('click', ()=>{
    showView(btn.dataset.view);
    if(phoneLayout.matches) setMenuOpen(false);    // on a phone the menu sits above the page: fold it away
  });
});

// Menu on the left: ✕ closes it, ☰ opens it (remembered on this device)
const MENU_KEY = 'campusAI.menuClosed';
const phoneLayout = window.matchMedia('(max-width: 700px)');
const menuToggle = document.getElementById('menuToggle');
function setMenuOpen(open, remember){
  document.getElementById('layout').classList.toggle('collapsed', !open);
  menuToggle.textContent = open ? '✕' : '☰';
  menuToggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
  menuToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
  if(remember){ try{ localStorage.setItem(MENU_KEY, open ? '0' : '1'); } catch(e){} }
}
menuToggle.addEventListener('click', ()=>{
  const open = document.getElementById('layout').classList.contains('collapsed');
  setMenuOpen(open, !phoneLayout.matches);
});
(function startMenu(){
  let closed = false;
  try{ closed = localStorage.getItem(MENU_KEY) === '1'; } catch(e){}
  setMenuOpen(!(closed || phoneLayout.matches));   // phones start with the menu folded away
})();
// the buttons on the Home cards
document.querySelectorAll('[data-go]').forEach(btn=>{
  btn.addEventListener('click', ()=> showView(btn.dataset.go));
});

// Signed-in user (or guest) and API calls
let currentUser = null;
// guest mode: not signed in. The Campus Navigator works fully; the AI
// Assistant allows a few questions a day (see guest.py on the server)
let isGuest = false;

// every call to the backend goes through here: if the sign-in has expired, or a guest reaches
// something that needs an account (401)
async function api(url, options = {}){
  const res = await fetch(url, {credentials: 'same-origin', ...options});
  if(res.status === 401){
    window.location.href = '/login';
    throw new Error('signed out');
  }
  const data = await res.json().catch(() => ({}));
  return {res, data};
}

// Account card (profile button in the header)
const accountOverlay = document.getElementById('accountOverlay');
const profileBtn = document.getElementById('profileBtn');

function fillProfile(user){
  const name = (user.full_name || '').trim();
  const initial = name.charAt(0).toUpperCase() || '?';
  document.getElementById('profileInitial').textContent = initial;
  document.getElementById('acctAvatar').textContent = initial;
  document.getElementById('acctName').textContent = name || 'Student';
  document.getElementById('detailName').textContent = name || 'Student';
  profileBtn.title = name ? `${name} · your account` : 'Your account';
  if(user.email){
    document.getElementById('detailEmail').textContent = user.email;
    document.getElementById('detailEmailRow').hidden = false;
  }
  // admins: a way to their dashboard (menu on the left + account card)
  const isAdmin = user.role === 'admin';
  document.getElementById('sideAdmin').hidden = !isAdmin;
  document.getElementById('adminRow').hidden = !isAdmin;
}

// someone who asked for an admin account: where their request is (account card)
function showAdminRequest(req){
  const row = document.getElementById('adminReqRow');
  if(!row) return;
  const text = {
    pending: 'Admin request: waiting for approval',
    rejected: 'Admin request was not approved',
  }[req && req.status];
  row.hidden = !text;
  if(!text) return;
  document.getElementById('adminReqText').textContent = text;
}

// "Profile" row (and the "Update Profile" button) show the student's details
const profileRow = document.getElementById('profileRow');
function toggleProfileDetails(show){
  const details = document.getElementById('profileDetails');
  const open = show === undefined ? details.hidden : show;
  details.hidden = !open;
  profileRow.setAttribute('aria-expanded', open ? 'true' : 'false');
  profileRow.classList.toggle('open', open);
}
profileRow.addEventListener('click', () => toggleProfileDetails());
document.getElementById('updateProfileBtn').addEventListener('click', () => toggleProfileDetails(true));

// Account card: "More" button while there is more to scroll to
const accountPanel = document.getElementById('accountPanel');
const acctScrollBtn = document.getElementById('acctScrollBtn');

function updateAccountScroll(){
  const more = accountPanel.scrollHeight - accountPanel.scrollTop - accountPanel.clientHeight > 12;
  document.getElementById('acctScrollFade').hidden = !more;
}
acctScrollBtn.addEventListener('click', () => {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  accountPanel.scrollBy({top: accountPanel.clientHeight * 0.7, behavior: reduced ? 'auto' : 'smooth'});
});
accountPanel.addEventListener('scroll', updateAccountScroll, {passive: true});
window.addEventListener('resize', () => { if(!accountOverlay.hidden) updateAccountScroll(); });
// opening "Profile" or "Change password" makes the card longer
new ResizeObserver(() => { if(!accountOverlay.hidden) updateAccountScroll(); })
  .observe(document.querySelector('.acct-menu'));
document.querySelectorAll('.acct-details, .acct-collapse').forEach(el => {
  new MutationObserver(updateAccountScroll).observe(el, {attributes: true, attributeFilter: ['hidden']});
});

function openAccount(){
  accountOverlay.classList.remove('closing');
  accountOverlay.hidden = false;
  profileBtn.setAttribute('aria-expanded', 'true');
  syncThemeSwitch();
  accountPanel.scrollTop = 0;
  requestAnimationFrame(updateAccountScroll);
  document.getElementById('acctClose').focus();
}
function closeAccount(){
  if(accountOverlay.hidden || accountOverlay.classList.contains('closing')) return;
  // play the slide-out, then hide
  accountOverlay.classList.add('closing');
  const done = () => {
    accountOverlay.classList.remove('closing');
    accountOverlay.hidden = true;
    toggleProfileDetails(false);
    togglePasswordPanel(false);
  };
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if(reduced) done(); else setTimeout(done, 180);
  profileBtn.setAttribute('aria-expanded', 'false');
  profileBtn.focus();
}

// Settings: appearance (light / dark)
function syncThemeSwitch(){
  const theme = document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
  document.querySelectorAll('.theme-opt').forEach(btn => {
    btn.setAttribute('aria-checked', btn.dataset.themeChoice === theme ? 'true' : 'false');
  });
  document.querySelector('.theme-switch').dataset.value = theme;
}
document.querySelectorAll('.theme-opt').forEach(btn => {
  btn.addEventListener('click', () => {
    // a short cross-fade so the whole page changes colour smoothly
    document.documentElement.classList.add('theme-changing');
    setTheme(btn.dataset.themeChoice);
    syncThemeSwitch();
    setTimeout(() => document.documentElement.classList.remove('theme-changing'), 400);
  });
});
syncThemeSwitch();

// Settings: change password
const passwordRow = document.getElementById('passwordRow');
const passwordPanel = document.getElementById('passwordPanel');
const passwordForm = document.getElementById('changePasswordForm');

function togglePasswordPanel(show){
  const open = show === undefined ? passwordPanel.hidden : show;
  passwordPanel.hidden = !open;
  passwordRow.setAttribute('aria-expanded', open ? 'true' : 'false');
  passwordRow.classList.toggle('open', open);
  if(!open){
    passwordForm.reset();
    showPasswordMessage('', '');
  } else {
    setTimeout(() => document.getElementById('currentPassword').focus(), 50);
  }
}
passwordRow.addEventListener('click', () => togglePasswordPanel());

function showPasswordMessage(error, success){
  const err = document.getElementById('passwordError');
  const ok = document.getElementById('passwordSuccess');
  err.textContent = error; err.hidden = !error;
  ok.textContent = success; ok.hidden = !success;
  if(error){ err.classList.remove('shake'); void err.offsetWidth; err.classList.add('shake'); }
}

passwordForm.addEventListener('submit', async event => {
  event.preventDefault();
  const current = document.getElementById('currentPassword').value;
  const next = document.getElementById('newPasswordSetting').value;
  const again = document.getElementById('confirmPasswordSetting').value;
  if(!current){ showPasswordMessage('Please enter your current password.', ''); return; }
  if(next.length < 8){ showPasswordMessage('Your new password must be at least 8 characters.', ''); return; }
  if(next !== again){ showPasswordMessage('The two new passwords do not match.', ''); return; }

  const btn = passwordForm.querySelector('button[type="submit"]');
  btn.disabled = true; btn.classList.add('is-busy');
  showPasswordMessage('', '');
  try{
    const {res, data} = await api('/auth/password/change', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({current_password: current, new_password: next}),
    });
    if(!res.ok){ showPasswordMessage(data.error || 'Your password could not be changed.', ''); return; }
    passwordForm.reset();
    showPasswordMessage('', 'Password updated. Any other devices signed in to your account have been signed out.');
  } catch(err){
    if(err.message !== 'signed out') showPasswordMessage('Could not reach the server. Please try again.', '');
  } finally {
    btn.disabled = false; btn.classList.remove('is-busy');
  }
});

profileBtn.addEventListener('click', openAccount);
document.getElementById('acctClose').addEventListener('click', closeAccount);
// clicking the dark area outside the card closes it
accountOverlay.addEventListener('click', e => { if(e.target === accountOverlay) closeAccount(); });
document.addEventListener('keydown', e => { if(e.key === 'Escape' && !accountOverlay.hidden) closeAccount(); });

document.getElementById('signOutBtn').addEventListener('click', async ()=>{
  if(!confirm('Are you sure you want to sign out?')) return;
  try{ await fetch('/auth/logout', {method: 'POST', credentials: 'same-origin'}); }
  finally{ window.location.href = '/login'; }
});

// Guest mode
function startGuestMode(allowance){
  isGuest = true;
  document.body.classList.add('guest');
  profileBtn.hidden = true;
  document.getElementById('signInBtn').hidden = false;
  document.getElementById('homeName').textContent = '';
  if(allowance && allowance.limit){
    document.getElementById('homeGuestLimit').textContent =
      `${allowance.limit} question${allowance.limit === 1 ? '' : 's'} a day`;
  }
  document.getElementById('chatInput').placeholder = 'Ask a question or speak...';
  updateGuestAllowance(allowance);
}

// the banner above the chat: "Guest mode · 7 of 10 questions left today"
function updateGuestAllowance(allowance){
  if(!isGuest || !allowance) return;
  const left = allowance.questions_left;
  document.getElementById('guestLeft').textContent = left > 0
    ? `${left} of ${allowance.limit} question${allowance.limit === 1 ? '' : 's'} left today`
    : 'no questions left today';
  const banner = document.getElementById('guestBanner');
  banner.hidden = false;
  banner.classList.toggle('used-up', left <= 0);
}

// Start-up: who is signed in, their chats, and which chat to show
async function boot(){
  let me;
  try{
    const res = await fetch('/auth/me', {credentials: 'same-origin'});
    me = await res.json();
  } catch(err){
    me = {user: null, guest: null};   // server unreachable: show the page as a guest
  }

  // the Home screen asks what to use; a link to a chat (/?chat=...) or to
  // a view (/#chat, /#navigate) opens that directly
  const chatFromUrl = new URLSearchParams(window.location.search).get('chat');

  if(!me.user){
    startGuestMode(me.guest);
    showViewForAddress(null);
    newChat();
    return;
  }

  currentUser = me.user;
  fillProfile(currentUser);
  showAdminRequest(currentUser.role === 'admin' ? null : me.admin_request);
  const firstName = currentUser.full_name.trim().split(' ')[0];
  document.getElementById('homeName').textContent = firstName ? `, ${firstName}` : '';
  showViewForAddress(chatFromUrl);

  await loadChatList();
  if(chatFromUrl) await openChat(chatFromUrl);
  else newChat();
}

function showViewForAddress(chatFromUrl){
  const hash = window.location.hash;
  if(chatFromUrl || hash === '#chat') showView('chatView');
  else if(hash.startsWith('#explore')) showView('exploreView');
  else if(hash === '#navigate') showView('navView');
  else showView('homeView');
}

// "Ask the AI Assistant about this" (Explorer pages): open a new chat with the question typed
// in.
function askAssistant(question){
  // keep the Explorer page in the history, so Back returns to it from the chat
  history.pushState(null, '', window.location.href);
  showView('chatView');
  newChat();
  const input = document.getElementById('chatInput');
  input.value = question;
  if(isGuest){
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
  } else {
    sendChat();
  }
}
// typing /#chat, /#explore... or /#navigate into the address bar (without reloading)
// switches view too -- and the Explorer's own links (#explore/module/...) work this way
window.addEventListener('hashchange', ()=> showViewForAddress(null));

// start once all the scripts (app.js, chat.js, explorer.js, navigation.js) have loaded
window.addEventListener('DOMContentLoaded', boot);
