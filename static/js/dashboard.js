(() => {
  const root = document.getElementById("dashboardRoot");
  const userRole = root?.dataset.userRole || "teacher";

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = String(text ?? "");
    return div.innerHTML;
  }

  if (userRole === "student") {
    const studentHistoryBody = document.getElementById("studentHistoryBody");
    const refreshStudentHistoryBtn = document.getElementById("refreshStudentHistoryBtn");

    async function loadStudentHistory() {
      const res = await fetch("/api/attendance/my-history");
      const data = await res.json();
      const rows = data.records || [];

      if (rows.length === 0) {
        studentHistoryBody.innerHTML = `<tr><td colspan="8" class="empty-state">No attendance records found for your Roll Number yet.</td></tr>`;
        return;
      }

      studentHistoryBody.innerHTML = rows
        .map((r) => {
          const badge =
            r.status === "Present"
              ? `<span class="badge badge-success">Present</span>`
              : `<span class="badge badge-danger">Absent</span>`;
          return `
            <tr>
              <td>${escapeHtml(r.session_date)}</td>
              <td><strong>${escapeHtml(r.subject)}</strong></td>
              <td>${escapeHtml(r.teacher_name)}</td>
              <td>${badge}</td>
              <td>${escapeHtml(r.first_seen)}</td>
              <td>${escapeHtml(r.last_seen)}</td>
              <td>${r.total_checks > 0 ? `${r.attention_pct}% (${r.attentive_checks}/${r.total_checks})` : "-"}</td>
              <td>${escapeHtml(r.source)}</td>
            </tr>
          `;
        })
        .join("");
    }

    refreshStudentHistoryBtn?.addEventListener("click", loadStudentHistory);
    loadStudentHistory();
    return;
  }

  // Teacher Dashboard
  const subjectFilterSelect = document.getElementById("subjectFilterSelect");
  const sessionSelect = document.getElementById("sessionSelect");
  const searchInput = document.getElementById("searchInput");
  const refreshReportBtn = document.getElementById("refreshReportBtn");
  const exportCsvBtn = document.getElementById("exportCsvBtn");

  const kpiTotal = document.getElementById("kpiTotal");
  const kpiPresent = document.getElementById("kpiPresent");
  const kpiAbsent = document.getElementById("kpiAbsent");
  const kpiAttention = document.getElementById("kpiAttention");
  const attendanceTableBody = document.getElementById("attendanceTableBody");

  let allRecords = [];

  async function loadSessions(keepSubject = true) {
    const selectedSubject = keepSubject ? subjectFilterSelect.value : "";
    const url = selectedSubject
      ? `/api/sessions?subject=${encodeURIComponent(selectedSubject)}`
      : "/api/sessions";

    const res = await fetch(url);
    const data = await res.json();
    const subjects = data.subjects || [];
    const sessions = data.sessions || [];

    const prevSubj = subjectFilterSelect.value;
    subjectFilterSelect.innerHTML =
      `<option value="">All My Subjects</option>` +
      subjects
        .map((s) => `<option value="${escapeHtml(s)}">${escapeHtml(s)}</option>`)
        .join("");
    if (subjects.includes(prevSubj)) {
      subjectFilterSelect.value = prevSubj;
    }

    sessionSelect.innerHTML = sessions
      .map(
        (s) =>
          `<option value="${s.id}">${escapeHtml(s.subject)} (${escapeHtml(s.session_date)})</option>`
      )
      .join("");

    await loadReport();
  }

  async function loadReport() {
    const sessionId = sessionSelect.value;
    if (!sessionId) {
      attendanceTableBody.innerHTML = `<tr><td colspan="10" class="empty-state">No sessions found for this subject.</td></tr>`;
      return;
    }

    exportCsvBtn.href = `/api/attendance/export?session_id=${sessionId}`;

    const res = await fetch(`/api/attendance/report?session_id=${sessionId}`);
    const data = await res.json();
    const summary = data.summary || {};

    kpiTotal.textContent = summary.total_students ?? 0;
    kpiPresent.textContent = summary.present_count ?? 0;
    kpiAbsent.textContent = summary.absent_count ?? 0;
    kpiAttention.textContent = `${summary.avg_attention ?? 0}%`;

    allRecords = data.records || [];
    renderTable();
  }

  function renderTable() {
    const q = searchInput.value.trim().toLowerCase();
    const filtered = allRecords.filter(
      (r) =>
        r.name.toLowerCase().includes(q) ||
        r.roll_no.toLowerCase().includes(q) ||
        r.department.toLowerCase().includes(q)
    );

    if (filtered.length === 0) {
      attendanceTableBody.innerHTML = `<tr><td colspan="10" class="empty-state">No matching records found.</td></tr>`;
      return;
    }

    attendanceTableBody.innerHTML = filtered
      .map((r) => {
        const isPresent = r.status === "Present";
        const statusBadge = isPresent
          ? `<span class="badge badge-success">Present</span>`
          : `<span class="badge badge-danger">Absent</span>`;
        const nextStatus = isPresent ? "Absent" : "Present";
        const btnLabel = isPresent ? "Mark Absent" : "Mark Present";

        return `
          <tr>
            <td><strong>${escapeHtml(r.roll_no)}</strong></td>
            <td>${escapeHtml(r.name)}</td>
            <td>${escapeHtml(r.department)}</td>
            <td>${statusBadge}</td>
            <td>${escapeHtml(r.first_seen)}</td>
            <td>${escapeHtml(r.last_seen)}</td>
            <td>${r.total_checks > 0 ? `${r.attention_pct}% (${r.attentive_checks}/${r.total_checks})` : "-"}</td>
            <td>${r.total_checks > 0 ? `${r.confidence}%` : "-"}</td>
            <td>${escapeHtml(r.source)}</td>
            <td>
              <button class="btn btn-secondary btn-small" data-student-id="${r.student_id}" data-next-status="${nextStatus}">
                ${btnLabel}
              </button>
            </td>
          </tr>
        `;
      })
      .join("");

    attendanceTableBody.querySelectorAll("[data-student-id]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const studentId = Number(btn.getAttribute("data-student-id"));
        const status = btn.getAttribute("data-next-status");
        await fetch("/api/attendance/manual", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            session_id: Number(sessionSelect.value),
            student_id: studentId,
            status,
          }),
        });
        await loadReport();
      });
    });
  }

  subjectFilterSelect.addEventListener("change", () => loadSessions(true));
  sessionSelect.addEventListener("change", loadReport);
  searchInput.addEventListener("input", renderTable);
  refreshReportBtn.addEventListener("click", () => loadSessions(true));

  loadSessions(false);
})();
