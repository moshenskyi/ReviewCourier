const resetToken = new URLSearchParams(window.location.hash.slice(1)).get("token");
window.history.replaceState(null, "", window.location.pathname);
if (resetToken && /^[a-f0-9]{64}$/.test(resetToken)) {
  document.getElementById("token").value = resetToken;
  document.getElementById("reset-link-error").hidden = true;
}
