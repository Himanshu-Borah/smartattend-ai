(() => {
  const sessionBar = document.querySelector(".session-bar");
  const userRole = sessionBar?.dataset.userRole || "teacher";

  const subjectInput = document.getElementById("subjectInput");
  const sessionDateInput = document.getElementById("sessionDateInput");
  const teacherSubjectsList = document.getElementById("teacherSubjectsList");
  const startSessionBtn = document.getElementById("startSessionBtn");
  const studentSessionSelect = document.getElementById("studentSessionSelect");

  const activeSessionLabel = document.getElementById("activeSessionLabel");
  const modelStatusBadge = document.getElementById("modelStatusBadge");
  const sessionTimer = document.getElementById("sessionTimer");

  const video = document.getElementById("classroomVideo");
  const overlay = document.getElementById("overlayCanvas");
  const cameraPlaceholder = document.getElementById("cameraPlaceholder");
  const toggleCameraBtn = document.getElementById("toggleCameraBtn");
  const scanOnceBtn = document.getElementById("scanOnceBtn");
  const autoScanToggle = document.getElementById("autoScanToggle");
  const aiStatusText = document.getElementById("aiStatusText");

  const liveAttendanceList = document.getElementById("liveAttendanceList");
  const presentCounter = document.getElementById("presentCounter");

  const chatMessages = document.getElementById("chatMessages");
  const chatForm = document.getElementById("chatForm");
  const chatSender = document.getElementById("chatSender");
  const chatInput = document.getElementById("chatInput");
  const raiseHandBtn = document.getElementById("raiseHandBtn");

  let activeSession = null;
  let stream = null;
  let scanIntervalId = null;
  let isScanning = false;
  let timerSeconds = 0;

  const captureCanvas = document.createElement("canvas");

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = String(text ?? "");
    return div.innerHTML;
  }

  function startClock() {
    setInterval(() => {
      timerSeconds += 1;
      const mins = String(Math.floor(timerSeconds / 60)).padStart(2, "0");
      const secs = String(timerSeconds % 60).padStart(2, "0");
      sessionTimer.textContent = `${mins}:${secs}`;
    }, 1000);
  }

  function updateSubjectsDatalist(subjects) {
    if (!teacherSubjectsList || !subjects) return;
    teacherSubjectsList.innerHTML = subjects
      .map((s) => `<option value="${escapeHtml(s)}"></option>`)
      .join("");
  }

  async function loadInitialSession() {
    if (userRole === "teacher") {
      if (sessionDateInput && !sessionDateInput.value) {
        sessionDateInput.value = new Date().toISOString().slice(0, 10);
      }
      const res = await fetch("/api/sessions");
      const data = await res.json();
      updateSubjectsDatalist(data.subjects || []);
      const sessions = data.sessions || [];
      if (sessions.length > 0 && subjectInput) {
        subjectInput.value = sessions[0].subject;
        activeSession = sessions[0];
        activeSessionLabel.textContent = `${activeSession.subject} (${activeSession.session_date})`;
        await Promise.all([refreshAttendance(), refreshChat(), checkModelReady()]);
      } else {
        await startOrLoadTeacherSession();
      }
      return;
    }

    // Student role: load available teacher sessions
    const res = await fetch("/api/sessions");
    const data = await res.json();
    const sessions = data.sessions || [];
    if (studentSessionSelect) {
      if (sessions.length === 0) {
        studentSessionSelect.innerHTML = `<option value="">No active classes yet</option>`;
        activeSessionLabel.textContent = "Waiting for a teacher to start a class";
        await checkModelReady();
        return;
      }
      studentSessionSelect.innerHTML = sessions
        .map(
          (s) =>
            `<option value="${s.id}">${escapeHtml(s.subject)} &mdash; ${escapeHtml(s.teacher_name)} (${escapeHtml(s.session_date)})</option>`
        )
        .join("");
      const first = sessions[0];
      activeSession = first;
      activeSessionLabel.textContent = `${first.subject} - ${first.teacher_name} (${first.session_date})`;
      await Promise.all([refreshAttendance(), refreshChat(), checkModelReady()]);
    }
  }

  async function startOrLoadTeacherSession() {
    if (userRole !== "teacher") return;
    const subject = subjectInput.value.trim() || "AI & Machine Learning";
    const session_date = sessionDateInput?.value || undefined;

    const res = await fetch("/api/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ subject, session_date }),
    });
    const data = await res.json();
    activeSession = data.session;
    updateSubjectsDatalist(data.subjects || []);
    activeSessionLabel.textContent = `${activeSession.subject} (${activeSession.session_date})`;
    await Promise.all([refreshAttendance(), refreshChat(), checkModelReady()]);
  }

  async function checkModelReady() {
    const res = await fetch("/api/students");
    const data = await res.json();
    const totalSamples = (data.students || []).reduce((acc, s) => acc + (s.sample_count || 0), 0);
    if (totalSamples > 0) {
      modelStatusBadge.className = "badge badge-success";
      modelStatusBadge.textContent = `AI Ready (${data.students.length} enrolled)`;
    } else {
      modelStatusBadge.className = "badge badge-warning";
      modelStatusBadge.textContent = "No faces enrolled yet";
    }
  }

  async function refreshAttendance() {
    if (!activeSession) return;
    const res = await fetch(`/api/attendance/report?session_id=${activeSession.id}`);
    if (!res.ok) return;
    const data = await res.json();
    const presentRows = (data.records || []).filter((r) => r.status === "Present");
    presentCounter.textContent = `${presentRows.length} Present`;

    if (presentRows.length === 0) {
      liveAttendanceList.innerHTML = `<p class="empty-state">No students marked yet.</p>`;
      return;
    }

    liveAttendanceList.innerHTML = presentRows
      .map((r) => {
        const attBadge =
          r.attention_pct >= 60
            ? `<span class="badge badge-success">${r.attention_pct}% Attentive</span>`
            : `<span class="badge badge-warning">${r.attention_pct}% Attentive</span>`;
        return `
          <div class="live-item">
            <div>
              <strong>${escapeHtml(r.name)} (${escapeHtml(r.roll_no)})</strong>
              <small>Last seen: ${escapeHtml(r.last_seen)} &middot; ${r.total_checks} checks</small>
            </div>
            ${attBadge}
          </div>
        `;
      })
      .join("");
  }

  async function refreshChat() {
    if (!activeSession) return;
    const res = await fetch(`/api/chat?session_id=${activeSession.id}`);
    if (!res.ok) return;
    const data = await res.json();
    const msgs = data.messages || [];

    if (msgs.length === 0) {
      chatMessages.innerHTML = `<p class="empty-state">No messages yet. Say hello!</p>`;
      return;
    }

    chatMessages.innerHTML = msgs
      .map(
        (m) => `
        <div class="chat-msg">
          <div class="chat-meta">
            <strong>${escapeHtml(m.sender)}</strong>
            <span>${escapeHtml((m.created_at || "").split(" ")[1] || m.created_at)}</span>
          </div>
          <div>${escapeHtml(m.message)}</div>
        </div>
      `
      )
      .join("");
    chatMessages.scrollTop = chatMessages.scrollHeight;
  }

  function drawDetections(detections, frameWidth, frameHeight) {
    overlay.width = video.clientWidth;
    overlay.height = video.clientHeight;
    const ctx = overlay.getContext("2d");
    ctx.clearRect(0, 0, overlay.width, overlay.height);

    if (!detections || detections.length === 0 || !frameWidth || !frameHeight) {
      return;
    }

    const scaleX = overlay.width / frameWidth;
    const scaleY = overlay.height / frameHeight;

    for (const det of detections) {
      const x = det.box.x * scaleX;
      const y = det.box.y * scaleY;
      const w = det.box.w * scaleX;
      const h = det.box.h * scaleY;

      let color = "#ef4444";
      if (det.recognized && det.attentive) color = "#22c55e";
      else if (det.recognized && !det.attentive) color = "#f59e0b";

      ctx.strokeStyle = color;
      ctx.lineWidth = 3;
      ctx.strokeRect(x, y, w, h);

      const label = det.recognized
        ? `${det.name} (${det.confidence}%) - ${det.attentive ? "Attentive" : "Eyes Away"}`
        : "Unknown Person";

      ctx.font = "600 13px sans-serif";
      const textWidth = ctx.measureText(label).width;
      const labelY = Math.max(24, y - 6);

      ctx.fillStyle = color;
      ctx.fillRect(x, labelY - 18, textWidth + 12, 22);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(label, x + 6, labelY - 3);
    }
  }

  async function scanCurrentFrame() {
    if (!stream || !activeSession || isScanning || video.videoWidth === 0) return;
    isScanning = true;
    try {
      captureCanvas.width = video.videoWidth;
      captureCanvas.height = video.videoHeight;
      const ctx = captureCanvas.getContext("2d");
      ctx.drawImage(video, 0, 0, captureCanvas.width, captureCanvas.height);
      const imageB64 = captureCanvas.toDataURL("image/jpeg", 0.82);

      const res = await fetch("/api/attendance/recognize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: activeSession.id,
          image: imageB64,
        }),
      });
      const data = await res.json();

      drawDetections(data.detections, data.frame_width, data.frame_height);

      if (!data.model_ready) {
        aiStatusText.textContent = "AI model not trained yet. Teacher must enroll faces first.";
      } else if (!data.detections || data.detections.length === 0) {
        aiStatusText.textContent = "No face detected in frame.";
      } else {
        const recognized = data.detections.filter((d) => d.recognized);
        if (recognized.length > 0) {
          const names = recognized
            .map((d) => `${d.name} (${d.attentive ? "Attentive" : "Away"})`)
            .join(", ");
          aiStatusText.textContent = `Verified in ${activeSession.subject}: ${names}`;
          await refreshAttendance();
        } else {
          aiStatusText.textContent = "Face detected, but not recognized as an enrolled student.";
        }
      }
    } catch (err) {
      aiStatusText.textContent = `Verification error: ${err.message}`;
    } finally {
      isScanning = false;
    }
  }

  function startAutoScanLoop() {
    stopAutoScanLoop();
    if (autoScanToggle.checked && stream) {
      scanIntervalId = setInterval(scanCurrentFrame, 3000);
    }
  }

  function stopAutoScanLoop() {
    if (scanIntervalId) {
      clearInterval(scanIntervalId);
      scanIntervalId = null;
    }
  }

  async function toggleCamera() {
    if (stream) {
      stopAutoScanLoop();
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
      video.srcObject = null;
      const ctx = overlay.getContext("2d");
      ctx.clearRect(0, 0, overlay.width, overlay.height);
      cameraPlaceholder.classList.remove("hidden");
      toggleCameraBtn.textContent = "Start Camera & AI";
      scanOnceBtn.disabled = true;
      aiStatusText.textContent = "Camera is off.";
      return;
    }

    if (!activeSession) {
      aiStatusText.textContent = "Please start or select a class session first.";
      return;
    }

    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" },
        audio: false,
      });
      video.srcObject = stream;
      cameraPlaceholder.classList.add("hidden");
      toggleCameraBtn.textContent = "Stop Camera";
      scanOnceBtn.disabled = false;
      aiStatusText.textContent = "Camera active. Running AI verification...";
      setTimeout(() => {
        scanCurrentFrame();
        startAutoScanLoop();
      }, 800);
    } catch (err) {
      aiStatusText.textContent = `Could not access webcam: ${err.message}`;
    }
  }

  if (startSessionBtn) {
    startSessionBtn.addEventListener("click", startOrLoadTeacherSession);
  }

  if (studentSessionSelect) {
    studentSessionSelect.addEventListener("change", async () => {
      const selectedId = Number(studentSessionSelect.value);
      if (!selectedId) return;
      const res = await fetch("/api/sessions");
      const data = await res.json();
      const found = (data.sessions || []).find((s) => s.id === selectedId);
      if (found) {
        activeSession = found;
        activeSessionLabel.textContent = `${found.subject} - ${found.teacher_name} (${found.session_date})`;
        await Promise.all([refreshAttendance(), refreshChat()]);
      }
    });
  }

  toggleCameraBtn.addEventListener("click", toggleCamera);
  scanOnceBtn.addEventListener("click", scanCurrentFrame);
  autoScanToggle.addEventListener("change", startAutoScanLoop);

  chatForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!activeSession) return;
    const message = chatInput.value.trim();
    if (!message) return;
    await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: activeSession.id,
        sender: chatSender.value.trim() || "Student",
        message,
      }),
    });
    chatInput.value = "";
    await refreshChat();
  });

  raiseHandBtn.addEventListener("click", async () => {
    if (!activeSession) return;
    const sender = chatSender.value.trim() || "Student";
    await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: activeSession.id,
        sender,
        message: "Raised hand to ask a question.",
      }),
    });
    await refreshChat();
  });

  startClock();
  loadInitialSession();
})();
