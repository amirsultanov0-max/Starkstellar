(()=>{
    'use strict';

    const landing =
        document.getElementById('orbitalLanding');

    if(!landing) return;

    const reduced = matchMedia(
        '(prefers-reduced-motion: reduce)'
    );

    const video = document.createElement('video');

    video.className = 'stellar-earth-video';
    video.src = './assets/cinematic/earth-optimized.mp4';
    video.poster = "./assets/cinematic/earth-borderless-poster.jpg";
    video.muted = true;
    video.defaultMuted = true;
    video.autoplay = true;
    video.loop = true;
    video.playsInline = true;
    video.preload = 'auto';

    video.setAttribute('muted','');
    video.setAttribute('playsinline','');
    video.setAttribute('aria-hidden','true');




    /* STELLAR_FRAME_CONTINUITY */

    video.style.opacity = '0';

    landing.prepend(video);

    const frozenFrame = document.createElement('canvas');

    frozenFrame.className = 'stellar-frozen-frame';
    frozenFrame.setAttribute('aria-hidden', 'true');
    frozenFrame.style.opacity = '0';

    video.after(frozenFrame);

    let generation = 0;
    let frameRequest = null;

    function cancelPendingFrame() {
        generation++;

        if (
            frameRequest !== null &&
            video.cancelVideoFrameCallback
        ) {
            video.cancelVideoFrameCallback(frameRequest);
        }

        frameRequest = null;
    }

    function preserveFrame() {
        cancelPendingFrame();

        if (
            video.readyState >= 2 &&
            video.videoWidth &&
            video.style.opacity === '1'
        ) {
            try {
                frozenFrame.width = 1920;

                frozenFrame.height = Math.round(
                    1920 * video.videoHeight /
                    video.videoWidth
                );

                frozenFrame.getContext('2d').drawImage(
                    video,
                    0, 0,
                    frozenFrame.width,
                    frozenFrame.height
                );

                frozenFrame.style.opacity = '1';

            } catch (error) {
                console.warn(
                    'Frame preservation unavailable.',
                    error
                );
            }
        }

        video.style.opacity = '0';
    }

    function revealFreshFrame(token) {
        if (token !== generation || !visible()) return;

        video.style.opacity = '1';

        requestAnimationFrame(() => {
            requestAnimationFrame(() => {
                if (
                    token === generation &&
                    visible()
                ) {
                    frozenFrame.style.opacity = '0';
                }
            });
        });
    }

    window.stellarBeforeNavigation = function(nextPage) {
        const overview =
            document.getElementById('page-overview');

        if (
            overview.classList.contains('active') &&
            nextPage !== 'overview'
        ) {
            preserveFrame();
        }
    };

    const credit = document.createElement('a');

    credit.className = 'stellar-footage-credit';
    credit.textContent = 'Orbital footage · NASA';
    credit.href =
      'https://science.nasa.gov/svs/4k-video-from-the-iss-april-2016/';
    credit.target = '_blank';
    credit.rel = 'noopener noreferrer';

    landing.append(credit);

    function visible(){
        return !document.hidden &&
          !landing.hidden &&
          !reduced.matches &&
          document.getElementById('page-overview')
            .classList.contains('active');
    }



    function syncVideo() {
        cancelPendingFrame();

        const token = generation;

        if (!visible()) {
            video.pause();
            return;
        }

        video.play().then(() => {
            if (
                token !== generation ||
                !visible()
            ) return;

            if (video.requestVideoFrameCallback) {
                frameRequest =
                    video.requestVideoFrameCallback(() => {
                        frameRequest = null;
                        revealFreshFrame(token);
                    });
            } else {
                requestAnimationFrame(() => {
                    revealFreshFrame(token);
                });
            }

        }).catch(() => {
            // The frozen frame or poster remains visible.
            console.info(
                'Orbital autoplay unavailable.'
            );
        });
    }

    video.addEventListener('error',()=>{
        video.style.display = 'none';

        landing.style.background =
          '#080f16 url("./intelligence-data/v35/after.png") center/cover';

        credit.hidden = true;

        console.warn('Orbital footage unavailable.');
    });

    document.addEventListener(
        'visibilitychange',
        syncVideo
    );

    reduced.addEventListener('change',syncVideo);

    const pages = [
        ...document.querySelectorAll('.page')
    ];

    let previous = null;

    function updatePage(){

        const current = pages.find(
            p=>p.classList.contains('active')
        );

        if(current && current !== previous){

            if(previous &&
       current.id !== 'page-overview' &&
       !reduced.matches){

                current.classList.remove(
                    'stellar-enter'
                );

                void current.offsetWidth;

                current.classList.add(
                    'stellar-enter'
                );

                current.addEventListener(
                    'animationend',
                    ()=>current.classList.remove(
                        'stellar-enter'
                    ),
                    {once:true}
                );
            }

            previous = current;
            syncVideo();
        }
    }

    const observer = new MutationObserver(
        updatePage
    );

    pages.forEach(page=>{
        observer.observe(page,{
            attributes:true,
            attributeFilter:['class']
        });
    });

    updatePage();
    syncVideo();

    console.info('Starkstellar motion system ready.');

})();


/* STELLAR_NAV_SCROLL_STATE */

(function installImmersiveNavigation() {
    const overview =
        document.getElementById('page-overview');

    const landing =
        document.getElementById('orbitalLanding');

    if (!overview || !landing) return;

    function syncNavigation() {
        const active =
            overview.classList.contains('active') &&
            !landing.hidden;

        document.body.classList.toggle(
            'stellar-nav-scrolled',
            active && window.scrollY > 24
        );
    }

    window.addEventListener(
        'scroll',
        syncNavigation,
        { passive: true }
    );

    new MutationObserver(syncNavigation).observe(
        overview,
        {
            attributes: true,
            attributeFilter: ['class']
        }
    );

    new MutationObserver(syncNavigation).observe(
        landing,
        {
            attributes: true,
            attributeFilter: ['hidden']
        }
    );

    syncNavigation();
})();
