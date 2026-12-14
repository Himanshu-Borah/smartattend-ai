(() => {
  const rollNoInput = document.getElementById("rollNo");
  const studentNameInput = document.getElementById("studentName");
  const departmentInput = document.getElementById("department");
  const emailInput = document.getElementById("email");

  const video = document.getElementById("enrollVideo");
  const enrollPlaceholder = document.getElementById("enrollPlaceholder");
  const startEnrollCamBtn = document.getElementById("startEnrollCamBtn");
  const captureSamplesBtn = document.getElementById("captureSamplesBtn");
  const photoUploadInput = document.getElementById("photoUploadInput");
  const uploadEnrollBtn = document.getElementById("uploadEnrollBtn");

  const progressWrap = document.getElementById("enrollProgressWrap");
  const progressBar = document.getElementById("enrollProgressBar");
  const progressText = document.getElementById("enrollProgressText");
  const enrollAlert = document.getElementById("enrollAlert");

  const studentsList = document.getElementById("studentsList");
  const retrainBtn = document.getElementById("retrainBtn");

  const captureCanvas = document.createElement("canvas");
  let stream = null;

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = String(text ?? "");
    return div.innerHTML;
  }

  function showAlert(message, type) {
    enrollAlert.textContent = message;
    enrollAlert.className = `alert ${type}`;
  }

  function hideAlert() {
    enrollAlert.className = "alert hidden";
  }

  function setProgress(pct, text) {
    progressWrap.classList.remove("hidden");
    progressBar.style.width = `${pct}%`;
    progressText.textContent = text;
  }

  async function loadStudents() {
    const res = await fetch("/api/students");
    const data = await res.json();
    const students = data.students || [];

    if (students.length === 0) {
      studentsList.innerHTML = `<p class="empty-state">No students enrolled yet.</p>`;
      return;
    }

    studentsList.innerHTML = students
      .map(
        (s) => `
        <div class="student-card">
          <div>
            <strong>${escapeHtml(s.name)} (${escapeHtml(s.roll_no)})</strong>
            <small>${escapeHtml(s.department)} &middot; ${s.sample_count} face sample(s)</small>
          </div>
          <button class="btn btn-danger btn-small" data-delete-id="${s.id}">Delete</button>
        </div>
      `
      )
      .join("");

    studentsList.querySelectorAll("[data-delete-id]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-delete-id");
        if (!confirm("Delete this student and retrain the AI model?")) return;
        await fetch(`/api/students/${id}`, { method: "DELETE" });
        await loadStudents();
      });
    });
  }

  async function toggleWebcam() {
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
      video.srcObject = null;
      enrollPlaceholder.classList.remove("hidden");
      startEnrollCamBtn.textContent = "Start Webcam";
      captureSamplesBtn.disabled = true;
      return;
    }

    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" },
        audio: false,
      });
      video.srcObject = stream;
      enrollPlaceholder.classList.add("hidden");
      startEnrollCamBtn.textContent = "Stop Webcam";
      captureSamplesBtn.disabled = false;
    } catch (err) {
      showAlert(`Could not start webcam: ${err.message}`, "error");
    }
  }

  async function submitEnrollment(images) {
    const roll_no = rollNoInput.value.trim();
    const name = studentNameInput.value.trim();
    const department = departmentInput.value.trim() || "Computer Science";
    const email = emailInput.value.trim();

    if (!roll_no || !name) {
      showAlert("Please enter Roll Number and Full Name first.", "error");
      return;
    }

    setProgress(85, "Extracting faces and training AI model...");

    const res = await fetch("/api/students/enroll", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ roll_no, name, department, email, images }),
    });
    const data = await res.json();

    if (!res.ok) {
      setProgress(0, "Failed");
      progressWrap.classList.add("hidden");
      showAlert(data.error || "Enrollment failed.", "error");
      return;
    }

    setProgress(100, "Done!");
    showAlert(
      `Enrolled ${data.student.name} with ${data.saved_count} valid face sample(s). ${data.training.message}`,
      "success"
    );
    await loadStudents();
  }

  async function captureAndEnroll() {
    hideAlert();
    if (!stream || video.videoWidth === 0) {
      showAlert("Please start the webcam first.", "error");
      return;
    }

    if (!rollNoInput.value.trim() || !studentNameInput.value.trim()) {
      showAlert("Please enter Roll Number and Full Name first.", "error");
      return;
    }

    captureSamplesBtn.disabled = true;
    const samples = [];
    const totalToCapture = 8;

    try {
      for (let i = 1; i <= totalToCapture; i++) {
        captureCanvas.width = video.videoWidth;
        captureCanvas.height = video.videoHeight;
        captureCanvas.getContext("2d").drawImage(video, 0, 0);
        samples.push(captureCanvas.toDataURL("image/jpeg", 0.88));
        setProgress(Math.round((i / totalToCapture) * 75), `Captured frame ${i} of ${totalToCapture}...`);
        await new Promise((r) => setTimeout(r, 260));
      }
      await submitEnrollment(samples);
    } finally {
      captureSamplesBtn.disabled = false;
    }
  }

  function fileToDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

  async function enrollFromUpload() {
    hideAlert();
    const files = Array.from(photoUploadInput.files || []);
    if (files.length === 0) {
      showAlert("Please choose one or more face photo files to upload.", "error");
      return;
    }

    setProgress(40, `Reading ${files.length} image(s)...`);
    const images = await Promise.all(files.map(fileToDataUrl));
    await submitEnrollment(images);
  }

  startEnrollCamBtn.addEventListener("click", toggleWebcam);
  captureSamplesBtn.addEventListener("click", captureAndEnroll);
  uploadEnrollBtn.addEventListener("click", enrollFromUpload);

  retrainBtn.addEventListener("click", async () => {
    retrainBtn.disabled = true;
    try {
      const res = await fetch("/api/train", { method: "POST" });
      const data = await res.json();
      showAlert(data.message, data.trained ? "success" : "error");
    } finally {
      retrainBtn.disabled = false;
    }
  });

  loadStudents();
})();
