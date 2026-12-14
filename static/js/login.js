(() => {
  const tabLoginBtn = document.getElementById("tabLoginBtn");
  const tabRegisterBtn = document.getElementById("tabRegisterBtn");
  const loginForm = document.getElementById("loginForm");
  const registerForm = document.getElementById("registerForm");
  const authAlert = document.getElementById("authAlert");

  const loginEmail = document.getElementById("loginEmail");
  const loginPassword = document.getElementById("loginPassword");

  const regRole = document.getElementById("regRole");
  const regRollWrap = document.getElementById("regRollWrap");
  const regName = document.getElementById("regName");
  const regRollNo = document.getElementById("regRollNo");
  const regDept = document.getElementById("regDept");
  const regEmail = document.getElementById("regEmail");
  const regPassword = document.getElementById("regPassword");

  function showAlert(msg, type = "error") {
    authAlert.textContent = msg;
    authAlert.className = `alert ${type}`;
    authAlert.style.marginBottom = "0.9rem";
  }

  function hideAlert() {
    authAlert.className = "alert hidden";
  }

  function switchTab(mode) {
    hideAlert();
    if (mode === "login") {
      tabLoginBtn.classList.add("active");
      tabRegisterBtn.classList.remove("active");
      loginForm.classList.remove("hidden");
      registerForm.classList.add("hidden");
    } else {
      tabRegisterBtn.classList.add("active");
      tabLoginBtn.classList.remove("active");
      registerForm.classList.remove("hidden");
      loginForm.classList.add("hidden");
    }
  }

  tabLoginBtn.addEventListener("click", () => switchTab("login"));
  tabRegisterBtn.addEventListener("click", () => switchTab("register"));

  regRole.addEventListener("change", () => {
    if (regRole.value === "student") {
      regRollWrap.classList.remove("hidden");
      regRollNo.required = true;
    } else {
      regRollWrap.classList.add("hidden");
      regRollNo.required = false;
    }
  });

  document.querySelectorAll(".demo-fill").forEach((btn) => {
    btn.addEventListener("click", () => {
      loginEmail.value = btn.getAttribute("data-email");
      loginPassword.value = btn.getAttribute("data-pass");
      loginForm.requestSubmit();
    });
  });

  loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideAlert();
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: loginEmail.value.trim(),
        password: loginPassword.value,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAlert(data.error || "Sign in failed.");
      return;
    }
    window.location.href = "/";
  });

  registerForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideAlert();
    const res = await fetch("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        role: regRole.value,
        name: regName.value.trim(),
        roll_no: regRollNo.value.trim(),
        department: regDept.value.trim(),
        email: regEmail.value.trim(),
        password: regPassword.value,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAlert(data.error || "Registration failed.");
      return;
    }
    window.location.href = "/";
  });
})();
