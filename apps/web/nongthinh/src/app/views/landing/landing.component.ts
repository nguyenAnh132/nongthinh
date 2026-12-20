import {
  Component,
  ElementRef,
  DestroyRef,
  OnInit,
  afterNextRender,
  inject,
  PLATFORM_ID,
  HostListener,
} from '@angular/core';
import { isPlatformBrowser } from '@angular/common';
import { RouterLink } from '@angular/router';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { AuthService } from '../../core/auth/auth.service';

@Component({
  selector: 'app-landing',
  standalone: true,
  imports: [RouterLink],
  templateUrl: './landing.component.html',
  styleUrl: './landing.component.scss',
})
export class LandingComponent implements OnInit {
  private readonly el = inject(ElementRef);
  private readonly destroyRef = inject(DestroyRef);
  private readonly platformId = inject(PLATFORM_ID);
  private readonly authService = inject(AuthService);
  private ctx: gsap.Context | null = null;

  /* ─── Mobile menu state ───────────────────────────── */
  mobileMenuOpen = false;

  ngOnInit(): void {
    if (!isPlatformBrowser(this.platformId)) {
      return;
    }
    this.authService.ensureMeLoaded().subscribe((isAuthenticated) => {
      if (isAuthenticated || this.authService.registrationRequired()) {
        this.authService.navigateAfterLogin();
      }
    });
  }

  /* ─── Testimonial slider state ─────────────────────── */
  activeTestimonial = 0;
  private testimonialInterval: ReturnType<typeof setInterval> | null = null;

  /* ─── Particle data ──────────────────────────────────── */
  heroParticles = [
    { id: 1, class: 'particle--leaf', x: 8, y: 15, size: 16 },
    { id: 2, class: 'particle--dot', x: 22, y: 55, size: 8 },
    { id: 3, class: 'particle--glow', x: 12, y: 70, size: 120 },
    { id: 4, class: 'particle--leaf', x: 38, y: 25, size: 12 },
    { id: 5, class: 'particle--dot', x: 52, y: 78, size: 6 },
    { id: 6, class: 'particle--glow', x: 78, y: 12, size: 100 },
    { id: 7, class: 'particle--leaf', x: 68, y: 45, size: 14 },
    { id: 8, class: 'particle--dot', x: 88, y: 30, size: 7 },
    { id: 9, class: 'particle--leaf', x: 92, y: 65, size: 18 },
    { id: 10, class: 'particle--dot', x: 45, y: 10, size: 5 },
    { id: 11, class: 'particle--glow', x: 55, y: 50, size: 80 },
    { id: 12, class: 'particle--leaf', x: 28, y: 82, size: 10 },
  ];

  /* ─── Benefits data ──────────────────────────────────── */
  benefits = [
    {
      icon: '',
      iconClass: 'benefit-icon--ai',
      title: 'AI phân tích bệnh lúa',
      desc: 'Công cụ thử nghiệm hỗ trợ nhận diện dấu hiệu trên ảnh lá lúa. Kết quả chỉ dùng để tham khảo.',
    },
    {
      icon: '',
      iconClass: 'benefit-icon--schedule',
      title: 'Đặt lịch phun thuốc',
      desc: 'Hướng phát triển: tìm và đặt lịch dịch vụ phun theo nhu cầu.',
    },
    {
      icon: '',
      iconClass: 'benefit-icon--land',
      title: 'Mua bán đất nông nghiệp',
      desc: 'Hướng phát triển: đăng và tìm tin mua bán, cho thuê đất nông nghiệp.',
    },
    {
      icon: '',
      iconClass: 'benefit-icon--scale',
      title: 'Công cụ cân lúa',
      desc: 'Tìm hiểu cách ghi lại khối lượng và số bao trong mỗi đợt cân.',
    },
  ];

  /* ─── Campaigns data (NEW) ─────────────────────────── */
  campaigns = [
    {
      image: 'images/green-campaign.png',
      category: 'Môi trường',
      title: 'Trồng 10,000 cây xanh cho đồng bằng sông Cửu Long',
      desc: 'Chiến dịch phủ xanh vùng đất trống, chống xâm nhập mặn và tạo lá chắn gió cho đồng ruộng.',
      progress: 72,
      goal: '10,000 cây',
    },
    {
      image: 'images/drone-farming.png',
      category: 'Công nghệ',
      title: 'Drone phun thuốc miễn phí cho 500 hộ nông dân',
      desc: 'Hỗ trợ nông dân tiếp cận công nghệ phun thuốc hiện đại, giảm 90% lượng nước sử dụng.',
      progress: 48,
      goal: '500 hộ dân',
    },
    {
      image: 'images/ai-agriculture.png',
      category: 'AI & Nông nghiệp',
      title: 'AI chẩn đoán bệnh lúa miễn phí toàn quốc',
      desc: 'Mở rộng dịch vụ AI phân tích bệnh lúa đến tất cả 63 tỉnh thành Việt Nam.',
      progress: 85,
      goal: '63 tỉnh thành',
    },
  ];

  /* ─── Expert advice data ─────────────────────────────── */
  expertAdvices = [
    {
      category: 'Quan sát',
      title: 'Ghi nhận dấu hiệu trên lá',
      content: 'Chụp ảnh rõ nét ở nhiều góc và ghi lại thời điểm thấy dấu hiệu.',
      name: 'Thông tin ảnh', role: 'Chuẩn bị trước khi tra cứu', avatar: 'Ả',
      imgBg: 'linear-gradient(135deg, #1a8a45 0%, #27ae60 50%, #6ddb96 100%)',
    },
    {
      category: 'Bối cảnh',
      title: 'Ghi lại điều kiện canh tác',
      content: 'Khi đặt câu hỏi, thêm thông tin về loại cây, giai đoạn sinh trưởng và thay đổi gần đây ngoài ruộng.',
      name: 'Thông tin ruộng', role: 'Chuẩn bị trước khi trao đổi', avatar: 'R',
      imgBg: 'linear-gradient(135deg, #e67e22 0%, #f39c12 50%, #f7dc6f 100%)',
    },
    {
      category: 'Trao đổi',
      title: 'Kiểm tra trước khi xử lý',
      content: 'Đối chiếu kết quả tham khảo với tình trạng thực tế và hỏi người có chuyên môn nếu còn chưa rõ.',
      name: 'Trao đổi thêm', role: 'Đối chiếu trước khi quyết định', avatar: 'T',
      imgBg: 'linear-gradient(135deg, #2980b9 0%, #3498db 50%, #85c1e9 100%)',
    },
  ];

  /* ─── Projects data (NEW) ──────────────────────────── */
  projects = [
    {
      image: 'images/drone-farming.png',
      category: 'Công nghệ cao',
      location: 'Đồng bằng sông Cửu Long',
      title: 'Ứng dụng Drone phun thuốc thông minh cho vùng lúa trọng điểm',
      desc: 'Khảo sát khả năng dùng drone hỗ trợ phun theo khu vực canh tác.',
    },
    {
      image: 'images/ai-agriculture.png',
      category: 'AI & Machine Learning',
      location: 'Toàn quốc',
      title: 'AI hỗ trợ quan sát ảnh lá lúa',
      desc: 'Ảnh lá lúa có thể hỗ trợ đối chiếu dấu hiệu ban đầu. Kết quả AI không thay thế đánh giá thực tế ngoài ruộng.',
    },
  ];

  /* ─── Testimonials data (NEW) ──────────────────────── */
  testimonials = [
    {
      name: 'Trao đổi với cộng đồng',
      role: 'Cộng đồng',
      initials: 'CĐ',
      avatarBg: 'linear-gradient(135deg, #27ae60, #2ecc71)',
      content: 'Đặt câu hỏi, đọc bài viết và chia sẻ kinh nghiệm canh tác sau khi đăng nhập.',
    },
    {
      name: 'Chọn ảnh rõ nét',
      role: 'Ảnh lá lúa',
      initials: 'ẢL',
      avatarBg: 'linear-gradient(135deg, #e67e22, #f39c12)',
      content: 'Chọn ảnh thấy rõ vùng lá cần kiểm tra; chỉ gửi ảnh khi tính năng phân tích có mô hình phù hợp.',
    },
    {
      name: 'Tìm hiểu sản phẩm',
      role: 'Danh mục',
      initials: 'DM',
      avatarBg: 'linear-gradient(135deg, #2980b9, #3498db)',
      content: 'Xem thông tin danh mục để tự đối chiếu với nhu cầu của mình.',
    },
    {
      name: 'Xem lại kết quả',
      role: 'Lịch sử',
      initials: 'LS',
      avatarBg: 'linear-gradient(135deg, #8e44ad, #9b59b6)',
      content: 'Mở lịch sử sau khi có kết quả phân tích đã lưu.',
    },
  ];

  /* ─── Pesticides data ────────────────────────────────── */
  pesticides = [
    {
      name: 'Tên sản phẩm', brand: 'Thông tin cơ bản', icon: '',
      desc: 'Đối chiếu tên đầy đủ và quy cách khi xem một mục trong danh mục.',
      bgGradient: 'linear-gradient(135deg, #edfaf3 0%, #d4f5e2 100%)',
    },
    {
      name: 'Nhà cung cấp', brand: 'Thông tin cơ bản', icon: '',
      desc: 'Xem tên đơn vị cung cấp và thông tin công bố của sản phẩm.',
      bgGradient: 'linear-gradient(135deg, #e8f4fd 0%, #d1ecf9 100%)',
    },
    {
      name: 'Nhãn sản phẩm', brand: 'Tài liệu', icon: '',
      desc: 'Ưu tiên đối chiếu nhãn và tài liệu chính thức thay vì chỉ đọc mô tả ngắn.',
      bgGradient: 'linear-gradient(135deg, #fef9e7 0%, #fbeaa6 100%)',
    },
    {
      name: 'Danh mục', brand: 'Tra cứu', icon: '',
      desc: 'Tra cứu theo nhóm sản phẩm để thu hẹp phạm vi tìm kiếm.',
      bgGradient: 'linear-gradient(135deg, #fef9e7 0%, #fbeaa6 100%)',
    },
    {
      name: 'Thông tin bổ sung', brand: 'Tra cứu', icon: '',
      desc: 'Ghi lại thông tin chưa rõ để kiểm tra với nhà cung cấp.',
      bgGradient: 'linear-gradient(135deg, #edfaf3 0%, #a8e6c1 100%)',
    },
    {
      name: 'Câu hỏi', brand: 'Trao đổi', icon: '',
      desc: 'Hỏi người có chuyên môn nếu thông tin chưa đủ để lựa chọn.',
      bgGradient: 'linear-gradient(135deg, #fef9e7 0%, #fbeaa6 100%)',
    },
  ];

  /* ─── Stats data ─────────────────────────────────────── */
  stats = [
    { icon: '', title: 'Cộng đồng', label: 'Trao đổi kinh nghiệm' },
    { icon: '', title: 'Ảnh cây', label: 'Tìm hiểu dấu hiệu trên lá lúa' },
    { icon: '', title: 'Danh mục', label: 'Tham khảo thông tin sản phẩm' },
    { icon: '', title: 'Trình duyệt', label: 'Dùng trên web' },
  ];

  /* ─── Features data ──────────────────────────────────── */
  features = [
    {
      icon: '',
      title: 'AI thông minh',
      desc: 'Hỗ trợ quan sát dấu hiệu trên ảnh cây trồng khi mô hình phù hợp đã sẵn sàng.',
    },
    {
      icon: '',
      title: 'Tài khoản riêng',
      desc: 'Đăng nhập để sử dụng tính năng dành cho tài khoản của mình.',
    },
    {
      icon: '',
      title: 'Dùng trên web',
      desc: 'Mở website trên trình duyệt điện thoại hoặc máy tính.',
    },
    {
      icon: '',
      title: 'Cộng đồng nông nghiệp',
      desc: 'Trao đổi câu hỏi và kinh nghiệm với các thành viên.',
    },
    {
      icon: '',
      title: 'Thông tin sản phẩm',
      desc: 'Tìm hiểu thông tin sản phẩm trước khi lựa chọn.',
    },
    {
      icon: '',
      title: 'Lịch sử tra cứu',
      desc: 'Xem lại kết quả phân tích ảnh đã lưu trong tài khoản.',
    },
  ];

  /* ─── Navbar scroll state ────────────────────────────── */
  private isScrolled = false;

  @HostListener('window:scroll')
  onWindowScroll(): void {
    if (!isPlatformBrowser(this.platformId)) return;
    const navbar = this.el.nativeElement.querySelector('#navbar');
    const topBar = this.el.nativeElement.querySelector('#top-bar');
    const scrollBtn = this.el.nativeElement.querySelector('#scroll-to-top');
    if (!navbar) return;
    const scrolled = window.scrollY > 60;
    if (scrolled !== this.isScrolled) {
      this.isScrolled = scrolled;
      if (scrolled) {
        navbar.classList.add('scrolled');
        topBar?.classList.add('hidden');
      } else {
        navbar.classList.remove('scrolled');
        topBar?.classList.remove('hidden');
      }
    }
    // Scroll to top button
    if (scrollBtn) {
      if (window.scrollY > 500) {
        scrollBtn.classList.add('visible');
      } else {
        scrollBtn.classList.remove('visible');
      }
    }
  }

  constructor() {
    afterNextRender(() => {
      if (!isPlatformBrowser(this.platformId)) return;
      // Ensure hero video plays after SSR hydration (browser autoplay policy)
      const video = this.el.nativeElement.querySelector(
        '.hero-bg-img'
      ) as HTMLVideoElement | null;
      if (video) {
        video.muted = true;
        video.play().catch(() => {
          // Autoplay blocked — silently ignore, video stays as static frame
        });
      }
      this.initGSAP();
      this.startTestimonialSlider();
    });

    this.destroyRef.onDestroy(() => {
      this.ctx?.revert();
      if (this.testimonialInterval) {
        clearInterval(this.testimonialInterval);
      }
    });
  }

  /* ─── Mobile Menu ────────────────────────────────────── */
  toggleMobileMenu(): void {
    this.mobileMenuOpen = !this.mobileMenuOpen;
  }

  closeMobileMenu(): void {
    this.mobileMenuOpen = false;
  }

  /* ─── Auth ───────────────────────────────────────────── */
  login(): void {
    this.authService.login();
  }

  /* ─── Scroll to Top ──────────────────────────────────── */
  scrollToTop(): void {
    if (isPlatformBrowser(this.platformId)) {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }

  /* ─── Testimonial Slider ─────────────────────────────── */
  goToTestimonial(index: number): void {
    this.activeTestimonial = index;
    this.updateTestimonialSlider();
  }

  private startTestimonialSlider(): void {
    this.testimonialInterval = setInterval(() => {
      this.activeTestimonial =
        (this.activeTestimonial + 1) % this.testimonials.length;
      this.updateTestimonialSlider();
    }, 5000);
  }

  private updateTestimonialSlider(): void {
    const track = this.el.nativeElement.querySelector(
      '#testimonials-track'
    ) as HTMLElement | null;
    if (!track) return;
    const card = track.querySelector('.testimonial-card') as HTMLElement | null;
    if (!card) return;
    const gap = 32; // matches CSS gap
    const cardWidth = card.offsetWidth + gap;
    gsap.to(track, {
      x: -this.activeTestimonial * cardWidth,
      duration: 0.6,
      ease: 'power2.out',
    });
  }

  /* ═══════════════════════════════════════════════════════
     GSAP INITIALIZATION
     ═══════════════════════════════════════════════════════ */
  private initGSAP(): void {
    gsap.registerPlugin(ScrollTrigger);

    const mm = gsap.matchMedia();

    mm.add(
      {
        isDesktop: '(min-width: 769px)',
        isMobile: '(max-width: 768px)',
        reduceMotion: '(prefers-reduced-motion: reduce)',
      },
      (context) => {
        const { reduceMotion } = context.conditions!;
        const dur = reduceMotion ? 0 : undefined;

        this.ctx = gsap.context(() => {
          this.animateHero(dur);
          this.animateParticles(dur);
          this.animateSections(dur);
          this.animateBenefits(dur);
          this.animateAdvice(dur);
          this.animateProjects(dur);
          this.animateTestimonials(dur);
          this.animatePesticides(dur);
          this.animateWhyUs(dur);
          this.init3DTilt();
        }, this.el.nativeElement);

        return () => {
          this.ctx?.revert();
        };
      }
    );
  }

  /* ─── Hero Animation ─────────────────────────────────── */
  private animateHero(dur?: number): void {
    const tl = gsap.timeline({
      defaults: { duration: dur ?? 0.8, ease: 'power3.out', overwrite: 'auto' },
    });

    tl.fromTo(
        '.hero-title-line',
        { autoAlpha: 0, y: 60 },
        { autoAlpha: 1, y: 0, duration: dur ?? 1, stagger: 0.2 }
      )
      .fromTo(
        '.hero-subtitle',
        { autoAlpha: 0, y: 30 },
        { autoAlpha: 1, y: 0 },
        '-=0.5'
      )
      .fromTo(
        '.hero-actions .btn',
        { autoAlpha: 0, y: 20 },
        { autoAlpha: 1, y: 0, stagger: 0.15 },
        '-=0.4'
      )
      .fromTo(
        '.hero-scroll-indicator',
        { autoAlpha: 0, y: 20 },
        { autoAlpha: 1, y: 0, duration: dur ?? 0.6 },
        '-=0.2'
      )
      .fromTo(
        '.hero-shape',
        { autoAlpha: 0, scale: 0.3 },
        {
          autoAlpha: 1,
          scale: 1,
          duration: dur ?? 1.2,
          stagger: 0.2,
          ease: 'elastic.out(1, 0.5)',
        },
        '-=0.8'
      );

    // Parallax on hero background
    gsap.to('.hero-bg-img', {
      y: 80,
      ease: 'none',
      scrollTrigger: {
        trigger: '.hero',
        start: 'top top',
        end: 'bottom top',
        scrub: true,
      },
    });

    // Parallax on hero shapes
    gsap.to('.hero-shape--1', {
      y: -60,
      rotation: 15,
      ease: 'none',
      scrollTrigger: {
        trigger: '.hero',
        start: 'top top',
        end: 'bottom top',
        scrub: true,
      },
    });

    gsap.to('.hero-shape--2', {
      y: -40,
      rotation: -10,
      ease: 'none',
      scrollTrigger: {
        trigger: '.hero',
        start: 'top top',
        end: 'bottom top',
        scrub: true,
      },
    });
  }

  /* ─── Floating Particles ─────────────────────────────── */
  private animateParticles(dur?: number): void {
    if (dur === 0) return; // skip for reduced motion
    const particles = this.el.nativeElement.querySelectorAll(
      '.particle'
    ) as NodeListOf<HTMLElement>;
    particles.forEach((p: HTMLElement, i: number) => {
      const duration = 3 + Math.random() * 4;
      const xMove = -20 + Math.random() * 40;
      const yMove = -20 + Math.random() * 40;

      gsap.to(p, {
        x: xMove,
        y: yMove,
        rotation: Math.random() * 360,
        duration: duration,
        repeat: -1,
        yoyo: true,
        ease: 'sine.inOut',
        delay: i * 0.3,
      });
    });
  }

  /* ─── Section Reveal ─────────────────────────────────── */
  private animateSections(dur?: number): void {
    const sections = this.el.nativeElement.querySelectorAll(
      '.section-reveal'
    ) as NodeListOf<HTMLElement>;
    sections.forEach((el: HTMLElement) => {
      const headerChildren = el.querySelectorAll('.section-header > *');
      if (headerChildren.length === 0) return;
      gsap.fromTo(headerChildren, 
        { autoAlpha: 0, y: 40 },
        {
          autoAlpha: 1,
          y: 0,
          stagger: 0.12,
          duration: dur ?? 0.8,
          ease: 'power2.out',
          overwrite: 'auto',
          scrollTrigger: {
            trigger: el,
            start: 'top 80%',
            toggleActions: 'play none none reverse',
          },
        }
      );
    });
  }

  /* ─── Benefits Animation ─────────────────────────────── */
  private animateBenefits(dur?: number): void {
    gsap.set('.benefit-card', { autoAlpha: 0, y: 60, scale: 0.95 });
    ScrollTrigger.batch('.benefit-card', {
      onEnter: (elements: Element[]) => {
        gsap.to(elements, {
          autoAlpha: 1,
          y: 0,
          scale: 1,
          stagger: 0.12,
          duration: dur ?? 0.7,
          ease: 'back.out(1.7)',
          overwrite: 'auto',
        });
      },
      start: 'top 85%',
      once: true,
    });

    // Benefit icon entrance
    const icons = this.el.nativeElement.querySelectorAll(
      '.benefit-icon'
    ) as NodeListOf<HTMLElement>;
    icons.forEach((icon: HTMLElement) => {
      gsap.fromTo(icon, 
        { scale: 0, rotation: -180 },
        {
          scale: 1,
          rotation: 0,
          duration: dur ?? 0.8,
          ease: 'back.out(1.7)',
          overwrite: 'auto',
          scrollTrigger: {
            trigger: icon,
            start: 'top 85%',
            toggleActions: 'play none none none',
          },
        }
      );
    });
  }

  /* ─── Expert Advice Animation ────────────────────────── */
  private animateAdvice(dur?: number): void {
    const cards = this.el.nativeElement.querySelectorAll(
      '.advice-card'
    ) as NodeListOf<HTMLElement>;
    cards.forEach((card: HTMLElement, i: number) => {
      gsap.fromTo(card, 
        { autoAlpha: 0, y: 50, rotationX: 10 },
        {
          autoAlpha: 1,
          y: 0,
          rotationX: 0,
          duration: dur ?? 0.8,
          delay: i * 0.15,
          ease: 'power2.out',
          overwrite: 'auto',
          scrollTrigger: {
            trigger: card,
            start: 'top 85%',
            toggleActions: 'play none none reverse',
          },
        }
      );
    });
  }

  /* ─── Projects Animation (NEW) ──────────────────────── */
  private animateProjects(dur?: number): void {
    const items = this.el.nativeElement.querySelectorAll(
      '.project-item'
    ) as NodeListOf<HTMLElement>;
    items.forEach((item: HTMLElement) => {
      const thumb = item.querySelector('.project-thumb');
      const content = item.querySelector('.project-content');

      if (thumb) {
        gsap.fromTo(thumb, 
          { autoAlpha: 0, x: -60 },
          {
            autoAlpha: 1,
            x: 0,
            duration: dur ?? 0.8,
            ease: 'power2.out',
            overwrite: 'auto',
            scrollTrigger: {
              trigger: item,
              start: 'top 80%',
              toggleActions: 'play none none reverse',
            },
          }
        );
      }

      if (content) {
        gsap.fromTo(content, 
          { autoAlpha: 0, x: 60 },
          {
            autoAlpha: 1,
            x: 0,
            duration: dur ?? 0.8,
            ease: 'power2.out',
            overwrite: 'auto',
            scrollTrigger: {
              trigger: item,
              start: 'top 80%',
              toggleActions: 'play none none reverse',
            },
          }
        );
      }
    });
  }

  /* ─── Testimonials Animation (NEW) ─────────────────── */
  private animateTestimonials(dur?: number): void {
    gsap.fromTo('.testimonials-slider', 
      { autoAlpha: 0, y: 40 },
      {
        autoAlpha: 1,
        y: 0,
        duration: dur ?? 0.8,
        ease: 'power2.out',
        overwrite: 'auto',
        scrollTrigger: {
          trigger: '.testimonials',
          start: 'top 80%',
          toggleActions: 'play none none reverse',
        },
      }
    );
  }

  /* ─── Pesticides Animation ───────────────────────────── */
  private animatePesticides(dur?: number): void {
    gsap.set('.pesticide-card', { autoAlpha: 0, y: 50 });
    ScrollTrigger.batch('.pesticide-card', {
      onEnter: (elements: Element[]) => {
        gsap.to(elements, {
          autoAlpha: 1,
          y: 0,
          stagger: 0.1,
          duration: dur ?? 0.7,
          ease: 'power2.out',
          overwrite: 'auto',
        });
      },
      start: 'top 85%',
      once: true,
    });

  }

  /* ─── Why Choose Us Animation ────────────────────────── */
  private animateWhyUs(dur?: number): void {
    // Stat cards entrance
    gsap.set('.stat-card', { autoAlpha: 0, y: 40, scale: 0.9 });
    ScrollTrigger.batch('.stat-card', {
      onEnter: (elements: Element[]) => {
        gsap.to(elements, {
          autoAlpha: 1,
          y: 0,
          scale: 1,
          stagger: 0.1,
          duration: dur ?? 0.6,
          ease: 'back.out(1.4)',
          overwrite: 'auto',
        });
      },
      start: 'top 85%',
      once: true,
    });

    // Feature cards entrance
    gsap.set('.feature-card', { autoAlpha: 0, y: 40 });
    ScrollTrigger.batch('.feature-card', {
      onEnter: (elements: Element[]) => {
        gsap.to(elements, {
          autoAlpha: 1,
          y: 0,
          stagger: 0.1,
          duration: dur ?? 0.6,
          ease: 'power2.out',
          overwrite: 'auto',
        });
      },
      start: 'top 85%',
      once: true,
    });
  }

  /* ─── 3D Hover Tilt ──────────────────────────────────── */
  private init3DTilt(): void {
    const cards = this.el.nativeElement.querySelectorAll(
      '.benefit-card, .pesticide-card, .advice-card, .stat-card, .feature-card'
    ) as NodeListOf<HTMLElement>;

    cards.forEach((card: HTMLElement) => {
      card.addEventListener('mousemove', (e: MouseEvent) => {
        const rect = card.getBoundingClientRect();
        const x = (e.clientX - rect.left) / rect.width - 0.5;
        const y = (e.clientY - rect.top) / rect.height - 0.5;

        gsap.to(card, {
          rotationY: x * 12,
          rotationX: -y * 12,
          y: -6,
          transformPerspective: 1000,
          ease: 'power1.out',
          duration: 0.3,
          overwrite: 'auto',
        });
      });

      card.addEventListener('mouseleave', () => {
        gsap.to(card, {
          rotationY: 0,
          rotationX: 0,
          y: 0,
          ease: 'power2.out',
          duration: 0.5,
          overwrite: 'auto',
        });
      });
    });
  }
}


