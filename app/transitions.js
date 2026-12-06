
(() => {
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    let currentTransition = null;
    let replaying = false;

    document.addEventListener('click', event => {
        if (replaying || reduced.matches) return;

        const button = event.target.closest(
            '.primary-nav [data-page], .mobile-nav [data-page]'
        );

        if (!button) return;

        const target = document.getElementById(
            'page-' + button.dataset.page
        );

        if (!target || target.classList.contains('active')) return;

        if (typeof document.startViewTransition !== 'function') return;

        event.preventDefault();
        event.stopImmediatePropagation();

        if (currentTransition) {
            currentTransition.skipTransition();
        }

        let navigated = false;

        const navigate = () => {
            if (navigated) return;
            navigated = true;
            replaying = true;

            try {
                button.click();
            } finally {
                replaying = false;
            }
        };

        try {
            const transition = document.startViewTransition(navigate);
            currentTransition = transition;

            transition.finished.catch(() => {
                navigate();
            }).finally(() => {
                if (currentTransition === transition) {
                    currentTransition = null;
                }
            });
        } catch {
            navigate();
        }

    }, true);
})();

