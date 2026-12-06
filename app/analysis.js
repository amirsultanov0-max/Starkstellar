
/* STARKSTELLAR — ANALYSIS WORKSPACE */

(function () {
    'use strict';

    function mountAnalysis() {
        if (document.documentElement.dataset.deployment === 'static-pilot') return;

        const page = document.getElementById(
            'page-comparisons'
        );

        const form = document.getElementById(
            'importForm'
        );

        const history = document.getElementById(
            'recentRuns'
        );

        if (!page || !form || !history) return;
        if (page.dataset.analysisMounted) return;

        // Preserve the existing backend form contract.

        const fields = {
            before: form.elements.namedItem('before'),
            after: form.elements.namedItem('after'),
            boundary: form.elements.namedItem('boundary'),
            dateBefore: form.elements.namedItem('period_1'),
            dateAfter: form.elements.namedItem('period_2')
        };

        const submit = form.querySelector(
            'button[type="submit"]'
        );

        const status = document.getElementById(
            'importStatus'
        );

        const advanced = form.querySelector('details');
        const requirements = form.querySelector('.field-help');

        if (
            Object.values(fields).some(x => !x) ||
            !submit || !status
        ) {
            console.error(
                'Analysis redesign: original fields missing.'
            );
            return;
        }

        page.dataset.analysisMounted = 'true';

        const paths = {
            image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m3 17 6-6 4 4 3-3 5 5"/>',
            upload: '<path d="M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5"/>',
            boundary: '<path d="m12 3 9 7-4 11H6L3 10Z"/><circle cx="12" cy="3" r="1"/><circle cx="21" cy="10" r="1"/><circle cx="6" cy="21" r="1"/>',
            settings: '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2" fill="currentColor"/><circle cx="15" cy="12" r="2" fill="currentColor"/><circle cx="9" cy="18" r="2" fill="currentColor"/>',
            arrow: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
            check: '<path d="m5 12 4 4L19 6"/>',
            close: '<path d="m6 6 12 12M18 6 6 18"/>',
            clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'
        };

        function icon(name, size = 20) {
            return `<svg width="${size}" height="${size}"
                viewBox="0 0 24 24" fill="none"
                stroke="currentColor" stroke-width="1.5"
                stroke-linecap="round"
                stroke-linejoin="round"
                aria-hidden="true">${paths[name]}</svg>`;
        }

        function el(tag, className, text) {
            const node = document.createElement(tag);
            if (className) node.className = className;
            if (text) node.textContent = text;
            return node;
        }

        function fileSize(bytes) {
            if (bytes >= 1048576) {
                return (bytes / 1048576).toFixed(1) + ' MiB';
            }
            return (bytes / 1024).toFixed(1) + ' KiB';
        }

        // Main workspace structure.

        const workspace = el('div', 'analysis-workspace');

        const hero = el('div', 'analysis-intro');

        hero.innerHTML = `
            <div class="analysis-intro-copy">
                <h1>Analysis</h1>
                <p>A new perspective on change.</p>
            </div>
        `;

        const tabs = el('div', 'analysis-tabs');
        tabs.setAttribute('role', 'tablist');
        tabs.setAttribute('aria-label', 'Analysis views');

        const newTab = el(
            'button', 'analysis-tab active', 'New analysis'
        );

        const historyTab = el(
            'button', 'analysis-tab', 'History'
        );

        newTab.type = historyTab.type = 'button';

        newTab.id = 'analysisNewTab';
        historyTab.id = 'analysisHistoryTab';

        const newView = el('div', 'analysis-new-view');
        const historyView = el('div', 'analysis-history-view');

        newView.id = 'analysisNewView';
        historyView.id = 'analysisHistoryView';

        newView.setAttribute('role', 'tabpanel');
        historyView.setAttribute('role', 'tabpanel');

        newView.setAttribute(
            'aria-labelledby', newTab.id
        );

        historyView.setAttribute(
            'aria-labelledby', historyTab.id
        );

        for (const [tab, view] of [
            [newTab, newView],
            [historyTab, historyView]
        ]) {
            tab.setAttribute('role', 'tab');
            tab.setAttribute('aria-controls', view.id);
        }

        tabs.append(newTab, historyTab);

        // Real upload controls using existing file inputs.

        function makeUpload(input, type, title, description) {
            const group = el('div', 'analysis-upload-group');
            const zone = el('label', 'analysis-dropzone');

            const symbol = el('span', 'analysis-upload-icon');
            symbol.innerHTML = icon(type, 28);

            const copy = el('span', 'analysis-upload-copy');
            const name = el(
                'strong', 'analysis-filename', title
            );

            const meta = el(
                'small', 'analysis-filemeta', description
            );

            copy.append(name, meta);

            input.classList.add('analysis-native-file');
            input.setAttribute('aria-label', title);

            zone.append(symbol, copy, input);

            const clear = el('button', 'analysis-clear-file');
            clear.type = 'button';
            clear.innerHTML = icon('close', 15);
            clear.setAttribute('aria-label', 'Remove ' + title);
            clear.title = 'Remove file';
            clear.hidden = true;

            const error = el('small', 'analysis-file-error');
            error.setAttribute('aria-live', 'polite');

            function validExtension(file) {
                if (!file) return true;

                const extensions = input.accept
                    .split(',')
                    .map(x => x.trim().toLowerCase())
                    .filter(x => x.startsWith('.'));

                return !extensions.length ||
                    extensions.some(ext =>
                        file.name.toLowerCase().endsWith(ext)
                    );
            }

            function update() {
                const file = input.files[0];
                const valid = validExtension(file);

                name.textContent = file ? file.name : title;

                meta.textContent = file
                    ? fileSize(file.size) + ' · Selected'
                    : description;

                zone.classList.toggle(
                    'has-file', Boolean(file)
                );

                zone.classList.toggle(
                    'invalid-file', !valid
                );

                clear.hidden = !file;

                input.setCustomValidity(
                    valid ? '' : 'Unsupported file format.'
                );

                error.textContent = valid
                    ? ''
                    : 'Please select a supported file format.';

                symbol.innerHTML = icon(
                    file && valid ? 'check' : type, 28
                );
            }

            input.addEventListener('change', update);

            clear.onclick = () => {
                input.value = '';
                input.dispatchEvent(
                    new Event('change', {bubbles: true})
                );
            };

            zone.addEventListener('dragover', event => {
                event.preventDefault();
                zone.classList.add('drag-active');
            });

            zone.addEventListener('dragleave', () => {
                zone.classList.remove('drag-active');
            });

            zone.addEventListener('drop', event => {
                event.preventDefault();
                zone.classList.remove('drag-active');

                const files = event.dataTransfer.files;

                if (!files.length) return;

                if (files.length !== 1) {
                    error.textContent =
                        'Select one file for this field.';
                    return;
                }

                if (!validExtension(files[0])) {
                    error.textContent =
                        'Unsupported file format.';
                    return;
                }

                try {
                    const transfer = new DataTransfer();
                    transfer.items.add(files[0]);
                    input.files = transfer.files;

                    input.dispatchEvent(
                        new Event('change', {bubbles: true})
                    );

                } catch {
                    error.textContent =
                        'Use the file picker in this browser.';
                }
            });

            group.append(zone, clear, error);
            update();

            return group;
        }

        function observationCard(title, input, date) {
            const card = el('section', 'analysis-observation');

            const heading = el(
                'h2', 'analysis-card-heading', title
            );

            const upload = makeUpload(
                input,
                'image',
                'Upload imagery',
                'GeoTIFF · 6 bands'
            );

            const dateLabel = el(
                'label', 'analysis-date-label'
            );

            dateLabel.append(
                el('span', '', 'Acquisition date'),
                date
            );

            card.append(heading, upload, dateLabel);
            return card;
        }

        const observations = el(
            'div', 'analysis-observations'
        );

        observations.append(
            observationCard(
                'Before', fields.before, fields.dateBefore
            ),
            observationCard(
                'After', fields.after, fields.dateAfter
            )
        );

        const boundary = el(
            'section', 'analysis-boundary'
        );

        const boundaryHeading = el(
            'div', 'analysis-boundary-heading'
        );

        boundaryHeading.innerHTML = `
            <h2>Area of interest</h2>
            <p>Define the observation boundary.</p>
        `;

        boundary.append(
            boundaryHeading,
            makeUpload(
                fields.boundary,
                'boundary',
                'Upload boundary',
                'GeoJSON or GeoPackage'
            )
        );

        // Keep the existing mask inputs and requirements.

        const settings = advanced ||
            document.createElement('details');

        settings.classList.add('analysis-advanced');

        let summary = settings.querySelector('summary');

        if (!summary) {
            summary = document.createElement('summary');
            settings.prepend(summary);
        }

        summary.innerHTML =
            icon('settings', 17) +
            '<span>Advanced settings</span>';

        if (requirements) settings.append(requirements);

        // Compact action deck.

        const action = el('div', 'analysis-action');

        const engine = el('div', 'analysis-engine');

        engine.innerHTML = `
            <strong>V0 · Mathematical analysis</strong>
            <small id="analysisReadiness"
                   aria-live="polite">
                Awaiting required inputs
            </small>
        `;

        submit.classList.add('analysis-run-button');
        submit.innerHTML = 'Run analysis ' + icon('arrow', 17);

        status.classList.add('analysis-process-status');

        action.append(engine, submit);
        const notice = document.createElement('small');
        notice.textContent = 'Public demonstration: submit only non-confidential imagery. Analysis results may be publicly accessible.';
        action.append(notice);

        // Move existing elements rather than creating
        // replacement backend fields or event handlers.

        form.replaceChildren(
            observations,
            boundary,
            settings,
            action,
            status
        );

        form.classList.add('stellar-analysis-form');
        newView.append(form);

        // Use the original dynamically populated run history.

        const historyTitle = el(
            'h2', '', 'Previous analyses'
        );

        historyView.append(historyTitle, history);

        workspace.append(
            hero, tabs, newView, historyView
        );

        page.replaceChildren(workspace);

        // Real tab navigation with keyboard support.

        function showHistory(enabled) {
            newView.hidden = enabled;
            historyView.hidden = !enabled;

            newTab.classList.toggle('active', !enabled);
            historyTab.classList.toggle('active', enabled);

            newTab.setAttribute(
                'aria-selected', String(!enabled)
            );

            historyTab.setAttribute(
                'aria-selected', String(enabled)
            );

            newTab.tabIndex = enabled ? -1 : 0;
            historyTab.tabIndex = enabled ? 0 : -1;
        }

        newTab.onclick = () => showHistory(false);
        historyTab.onclick = () => showHistory(true);

        tabs.addEventListener('keydown', event => {
            if (![
                'ArrowLeft', 'ArrowRight', 'Home', 'End'
            ].includes(event.key)) return;

            event.preventDefault();

            const show =
                event.key === 'End' ||
                (event.key !== 'Home' &&
                 document.activeElement === newTab);

            showHistory(show);
            (show ? historyTab : newTab).focus();
        });

        showHistory(false);

        // Check actual client-side input readiness.
        // Geographic validation remains server-side.

        function updateReadiness() {
            const before = fields.dateBefore.value;
            const after = fields.dateAfter.value;

            const wrongOrder =
                before && after && after <= before;

            fields.dateAfter.setCustomValidity(
                wrongOrder
                    ? 'After date must follow the before date.'
                    : ''
            );

            const inputs = Array.from(form.elements)
                .filter(x => x.tagName === 'INPUT');

            const missing = inputs.filter(
                x => x.required && !x.value
            );

            const invalid = inputs.some(
                x => x.validity && x.validity.customError
            );

            const ready = document.getElementById(
                'analysisReadiness'
            );

            if (!ready) return;

            if (invalid) {
                ready.textContent =
                    'Check file formats and observation dates';
            } else if (missing.length) {
                ready.textContent =
                    'Awaiting required inputs';
            } else {
                ready.textContent =
                    'Inputs selected · Server validation pending';
            }

            action.classList.toggle(
                'inputs-ready',
                !invalid && missing.length === 0
            );
        }

        form.addEventListener('input', updateReadiness);
        form.addEventListener('change', updateReadiness);

        updateReadiness();

        console.info(
            'Starkstellar Analysis workspace ready.'
        );
    }

    if (document.readyState === 'loading') {
        document.addEventListener(
            'DOMContentLoaded', mountAnalysis, {once: true}
        );
    } else {
        mountAnalysis();
    }
})();
