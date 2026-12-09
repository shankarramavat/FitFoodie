const homeEl = document.querySelector(".home");
const parallaxEl = document.querySelector(".home .home-parallax-img");

if (homeEl && parallaxEl) {
  homeEl.onmousemove = (e) => {
    const x = (window.innerWidth - e.pageX * 2) / 90;
    const y = (window.innerHeight - e.pageY * 2) / 90;
    parallaxEl.style.transform = `translateX(${y}px) translateY(${x}px)`;
  };

  homeEl.onmouseleave = () => {
    parallaxEl.style.transform = "translateX(0px) translateY(0px)";
  };
}

const mobileMenuBtn = document.getElementById("mobile-menu-btn");
const mainNavbar = document.getElementById("main-navbar");
if (mobileMenuBtn && mainNavbar) {
  mobileMenuBtn.addEventListener("click", () => {
    mainNavbar.classList.toggle("active");
  });
}
