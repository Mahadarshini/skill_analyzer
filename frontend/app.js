const form = document.getElementById("analyze-form");
const submitBtn = document.getElementById("submit-btn");
const btnLabel = document.getElementById("btn-label");
const statusEl = document.getElementById("status");
const errorEl = document.getElementById("error");
const resultEl = document.getElementById("result");
const reportFrame = document.getElementById("report-frame");
const pdfLink = document.getElementById("pdf-link");
const htmlLink = document.getElementById("html-link");

function setLoading(isLoading, message) {
  submitBtn.disabled = isLoading;
  submitBtn.classList.toggle("opacity-60", isLoading);
  btnLabel.innerHTML = isLoading
    ? '<span class="spinner inline-block align-middle mr-2"></span> Analyzing...'
    : "Generate Report";
  statusEl.classList.toggle("hidden", !isLoading);
  if (isLoading) statusEl.textContent = message || "Fetching profiles and running analysis. This can take 20-60 seconds...";
}

function showError(message) {
  errorEl.textContent = message;
  errorEl.classList.remove("hidden");
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  errorEl.classList.add("hidden");
  resultEl.classList.add("hidden");

  const formData = new FormData(form);
  const payload = {
    github_url: formData.get("github_url")?.trim(),
    leetcode_url: formData.get("leetcode_url")?.trim() || null,
    kaggle_url: formData.get("kaggle_url")?.trim() || null,
  };

  setLoading(true);

  try {
    const resp = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    const data = await resp.json();

    if (!resp.ok) {
      throw new Error(data.detail || "Something went wrong while generating the report.");
    }

    pdfLink.href = data.pdf_url;
    htmlLink.href = data.html_url;
    reportFrame.src = data.html_url;
    resultEl.classList.remove("hidden");
    resultEl.scrollIntoView({ behavior: "smooth" });
  } catch (err) {
    showError(err.message);
  } finally {
    setLoading(false);
  }
});
