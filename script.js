const header = document.querySelector('header');

function updateParallax() {
    // The '0.5' value determines the speed of the parallax effect.
    // It must stay between 0 and 1, otherwise the page background is revealed.
    // Overscroll can make scrollY negative, hence the clamp.
    const offset = Math.min(Math.max(window.scrollY, 0), header.offsetHeight) * 0.5;
    header.style.setProperty('--parallax', `${offset}px`);
}

document.addEventListener('scroll', updateParallax, { passive: true });
updateParallax();
