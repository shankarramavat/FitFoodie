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

if (typeof $ !== "undefined") {
  $(".menu-btn").click(function () {
    $(".navbar .menu").toggleClass("active");
    $(".menu-btn i").toggleClass("active");
  });
}
