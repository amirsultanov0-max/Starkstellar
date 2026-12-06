
(() => {
    function prepareVideo() {
        const video = document.querySelector('.stellar-earth-video');

        if (!video) return;

        video.preload = 'auto';

        if (!video.poster) {
            video.poster = './assets/cinematic/earth-poster.jpg';
        }
    }

    prepareVideo();

    const observer = new MutationObserver(prepareVideo);

    observer.observe(document.body, {
        childList: true,
        subtree: true
    });
})();

