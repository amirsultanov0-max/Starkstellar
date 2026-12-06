const researchReport = document.getElementById('starkstellar-research-report');

researchReport?.querySelectorAll('button[data-report-target]').forEach(button => {
  button.addEventListener('click', () => {
    const heading = document.getElementById(button.dataset.reportTarget);
    if (!heading || !researchReport.contains(heading)) return;
    heading.focus({ preventScroll: true });
    heading.scrollIntoView({ block: 'start' });
  });
});
