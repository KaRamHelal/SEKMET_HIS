(() => {
  window.addEventListener("DOMContentLoaded", () => {
    const config = document.getElementById("sekmet-demo-login-config");
    if (!config || window.location.hostname !== config.dataset.host) {
      return;
    }

    document.body.classList.add("sekmet-demo-login");
    document.querySelector(".sekmet-powered-by-text")?.remove();

    const username = document.querySelector('input[name="username"]');
    const password = document.querySelector('input[name="password"]');
    if (username && config.dataset.username) {
      username.value = config.dataset.username;
      username.dispatchEvent(new Event("input", { bubbles: true }));
    }
    if (password && config.dataset.password) {
      password.value = config.dataset.password;
      password.dispatchEvent(new Event("input", { bubbles: true }));
    }
  });
})();
