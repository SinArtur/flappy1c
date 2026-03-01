/*
  Flappy-style game for Telegram WebApp.
*/

(() => {
  const tg = window.Telegram?.WebApp;
  const API_BASE_URL = (window.APP_CONFIG?.apiBaseUrl || '').replace(/\/$/, '');

  if (tg) {
    tg.ready();
    tg.expand();
  }

  async function submitScore(score) {
    if (!tg?.initData) {
      console.warn('Telegram initData is empty, score submit skipped.');
      return;
    }

    const url = `${API_BASE_URL}/api/score`;

    try {
      const response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          score,
          initData: tg.initData
        })
      });

      if (!response.ok) {
        const payload = await response.text();
        console.warn('Score submit failed:', response.status, payload);
      }
    } catch (error) {
      console.error('Score submit error:', error);
    }
  }

  const canvas = document.getElementById('gameCanvas');
  const ctx = canvas.getContext('2d');

  const startOverlay = document.getElementById('overlayStart');
  const gameOverOverlay = document.getElementById('overlayGameOver');
  const startBtn = document.getElementById('startBtn');
  const restartBtn = document.getElementById('restartBtn');
  const scoreValue = document.getElementById('scoreValue');
  const finalScore = document.getElementById('finalScore');

  const CONFIG = {
    gravity: 1200,
    jumpForce: -380,
    playerRadius: 24,

    basePipeSpeed: 150,
    speedIncreaseEvery: 5,
    speedStep: 12,
    maxPipeSpeed: 290,

    spawnInterval: 1500,

    gapStart: 190,
    gapDecreaseEvery: 4,
    gapStep: 8,
    gapMin: 120,

    pipeWidth: 78,
    groundHeight: 42
  };

  class Player {
    constructor(x, y, radius) {
      this.x = x;
      this.y = y;
      this.radius = radius;
      this.velocityY = 0;
    }

    reset(x, y) {
      this.x = x;
      this.y = y;
      this.velocityY = 0;
    }

    jump() {
      this.velocityY = CONFIG.jumpForce;
    }

    update(deltaSec) {
      this.velocityY += CONFIG.gravity * deltaSec;
      this.y += this.velocityY * deltaSec;
    }

    draw(context) {
      context.fillStyle = 'rgba(0,0,0,0.22)';
      context.beginPath();
      context.arc(this.x + 2, this.y + 4, this.radius, 0, Math.PI * 2);
      context.fill();

      const grad = context.createRadialGradient(
        this.x - 8,
        this.y - 10,
        6,
        this.x,
        this.y,
        this.radius
      );
      grad.addColorStop(0, '#fff3a6');
      grad.addColorStop(1, '#f2c100');
      context.fillStyle = grad;
      context.beginPath();
      context.arc(this.x, this.y, this.radius, 0, Math.PI * 2);
      context.fill();

      context.strokeStyle = '#ffffff';
      context.lineWidth = 2;
      context.stroke();

      context.fillStyle = '#fff';
      context.font = `${Math.floor(this.radius * 0.95)}px Arial Black, sans-serif`;
      context.textAlign = 'center';
      context.textBaseline = 'middle';
      context.fillText('1C', this.x, this.y + 1);
    }

    getBounds() {
      return {
        left: this.x - this.radius,
        right: this.x + this.radius,
        top: this.y - this.radius,
        bottom: this.y + this.radius
      };
    }
  }

  class PipePair {
    constructor(x, gapY, gapHeight, width) {
      this.x = x;
      this.gapY = gapY;
      this.gapHeight = gapHeight;
      this.width = width;
      this.scored = false;
    }

    update(deltaSec, speed) {
      this.x -= speed * deltaSec;
    }

    draw(context, canvasHeight, groundHeight) {
      const topHeight = Math.max(20, this.gapY - this.gapHeight / 2);
      const bottomY = this.gapY + this.gapHeight / 2;
      const bottomHeight = canvasHeight - groundHeight - bottomY;

      const drawHamsterPipe = (x, y, w, h, label) => {
        if (h <= 0) return;

        const faceTop = y + 8;
        const faceHeight = Math.min(34, Math.max(18, h - 16));

        const pipeGradient = context.createLinearGradient(x, y, x + w, y);
        pipeGradient.addColorStop(0, '#174f9d');
        pipeGradient.addColorStop(1, '#2b78de');
        context.fillStyle = pipeGradient;
        context.fillRect(x, y, w, h);

        context.fillStyle = 'rgba(255,255,255,0.15)';
        context.fillRect(x + 4, y + 4, Math.max(w - 8, 0), Math.min(8, h));

        if (h > 28) {
          const headCx = x + w / 2;
          const headCy = faceTop + faceHeight * 0.72;
          const headRx = Math.min((w - 16) / 2, faceHeight * 0.64);
          const headRy = headRx * 0.9;

          // Hamster head
          const headGradient = context.createLinearGradient(headCx, headCy - headRy, headCx, headCy + headRy);
          headGradient.addColorStop(0, '#b9dcff');
          headGradient.addColorStop(1, '#88bcfd');
          context.fillStyle = headGradient;
          context.beginPath();
          context.ellipse(headCx, headCy, headRx, headRy, 0, 0, Math.PI * 2);
          context.fill();

          const eyeY = headCy + headRy * 0.38;

          // Big square-ish beanie: covers full top of the head.
          const hatTop = y - 9;
          const hatLeft = x - 3;
          const hatRight = x + w + 3;
          const hatMid = (hatLeft + hatRight) / 2;

          const cuffTop = faceTop + 1;
          let cuffBottom = faceTop + 16;
          const maxCuffBottom = eyeY - 1;
          if (cuffBottom > maxCuffBottom) cuffBottom = maxCuffBottom;
          if (cuffBottom <= cuffTop + 3) cuffBottom = cuffTop + 3;

          const crownBottom = cuffTop + 4;
          const crownTop = hatTop + 1;

          // Beanie crown (flat/square profile)
          const crownPath = new Path2D();
          crownPath.moveTo(hatLeft + 2, crownBottom);
          crownPath.lineTo(hatLeft + 1, crownTop + 7);
          crownPath.quadraticCurveTo(hatLeft + 1, crownTop, hatLeft + 8, crownTop);
          crownPath.lineTo(hatRight - 8, crownTop);
          crownPath.quadraticCurveTo(hatRight - 1, crownTop, hatRight - 1, crownTop + 7);
          crownPath.lineTo(hatRight - 2, crownBottom);
          crownPath.closePath();

          const crownGradient = context.createLinearGradient(hatMid, crownTop, hatMid, crownBottom + 3);
          crownGradient.addColorStop(0, '#ff2f4d');
          crownGradient.addColorStop(0.55, '#de002d');
          crownGradient.addColorStop(1, '#bf0026');
          context.fillStyle = crownGradient;
          context.fill(crownPath);

          context.save();
          context.clip(crownPath);
          context.strokeStyle = 'rgba(115, 0, 18, 0.3)';
          context.lineWidth = 1;
          for (let rx = hatLeft + 1; rx <= hatRight - 1; rx += 2.4) {
            context.beginPath();
            context.moveTo(rx, crownTop + 1);
            context.lineTo(rx - 0.8, crownBottom + 3);
            context.stroke();
          }
          context.restore();

          // Folded cuff
          const cuffPath = new Path2D();
          cuffPath.moveTo(hatLeft + 2, cuffTop);
          cuffPath.lineTo(hatRight - 2, cuffTop);
          cuffPath.quadraticCurveTo(hatRight, cuffTop, hatRight, cuffTop + 2);
          cuffPath.lineTo(hatRight, cuffBottom - 1);
          cuffPath.quadraticCurveTo(hatMid, cuffBottom + 4, hatLeft, cuffBottom - 1);
          cuffPath.lineTo(hatLeft, cuffTop + 2);
          cuffPath.quadraticCurveTo(hatLeft, cuffTop, hatLeft + 2, cuffTop);
          cuffPath.closePath();

          const cuffGradient = context.createLinearGradient(hatMid, cuffTop, hatMid, cuffBottom + 1);
          cuffGradient.addColorStop(0, '#d8002b');
          cuffGradient.addColorStop(1, '#a90020');
          context.fillStyle = cuffGradient;
          context.fill(cuffPath);

          context.save();
          context.clip(cuffPath);
          context.strokeStyle = 'rgba(102, 0, 18, 0.35)';
          context.lineWidth = 1;
          for (let rx = hatLeft + 1; rx <= hatRight - 1; rx += 2.1) {
            context.beginPath();
            context.moveTo(rx, cuffTop);
            context.lineTo(rx, cuffBottom + 1);
            context.stroke();
          }
          context.restore();

          context.fillStyle = 'rgba(255, 170, 185, 0.18)';
          context.beginPath();
          context.ellipse(hatMid - 13, crownTop + 6, 13, 7, -0.25, 0, Math.PI * 2);
          context.fill();

          // Eyes and nose remain visible (hat does not overlap)
          context.fillStyle = '#232323';
          context.beginPath();
          context.arc(headCx - headRx * 0.38, eyeY, 2.9, 0, Math.PI * 2);
          context.arc(headCx + headRx * 0.38, eyeY, 2.9, 0, Math.PI * 2);
          context.fill();

          context.fillStyle = '#315a98';
          context.beginPath();
          context.arc(headCx, eyeY + 6, 2.1, 0, Math.PI * 2);
          context.fill();

          context.fillStyle = '#0f2f63';
          context.font = 'bold 12px "Trebuchet MS", sans-serif';
          context.textAlign = 'center';
          context.fillText(label, x + w / 2, y + Math.min(h - 10, 56));
        }
      };

      drawHamsterPipe(this.x, 0, this.width, topHeight, 'Go Hamster');
      drawHamsterPipe(this.x, bottomY, this.width, bottomHeight, 'Golang Hamster');
    }

    collidesWith(playerBounds) {
      const pipeLeft = this.x;
      const pipeRight = this.x + this.width;
      const gapTop = this.gapY - this.gapHeight / 2;
      const gapBottom = this.gapY + this.gapHeight / 2;

      const horizontalHit = playerBounds.right > pipeLeft && playerBounds.left < pipeRight;
      const verticalHit = playerBounds.top < gapTop || playerBounds.bottom > gapBottom;

      return horizontalHit && verticalHit;
    }

    isOffscreen() {
      return this.x + this.width < 0;
    }
  }

  class Game {
    constructor() {
      this.state = 'start';
      this.player = new Player(canvas.width * 0.3, canvas.height * 0.45, CONFIG.playerRadius);
      this.pipes = [];
      this.score = 0;
      this.lastSpawn = 0;
      this.lastTime = 0;
      this.pipeSpeed = CONFIG.basePipeSpeed;
      this.gapSize = CONFIG.gapStart;
      this.scoreSubmittedForRound = false;

      this.bindEvents();
      requestAnimationFrame((ts) => this.loop(ts));
    }

    bindEvents() {
      const action = () => {
        if (this.state === 'start') {
          this.start();
          return;
        }

        if (this.state === 'playing') {
          this.player.jump();
          this.haptic('light');
        }
      };

      startBtn.addEventListener('click', () => this.start());
      restartBtn.addEventListener('click', () => this.restart());

      window.addEventListener('pointerdown', (e) => {
        if (e.target === startBtn || e.target === restartBtn) return;
        action();
      });

      window.addEventListener('keydown', (e) => {
        if (e.code === 'Space') {
          e.preventDefault();
          action();
        }
      });
    }

    haptic(level = 'medium') {
      if (tg?.HapticFeedback?.impactOccurred) {
        tg.HapticFeedback.impactOccurred(level);
      } else if (navigator.vibrate) {
        navigator.vibrate(15);
      }
    }

    start() {
      this.state = 'playing';
      startOverlay.classList.remove('visible');
      gameOverOverlay.classList.remove('visible');
      this.player.jump();
      this.haptic('medium');
    }

    restart() {
      this.state = 'start';
      this.pipes = [];
      this.score = 0;
      this.pipeSpeed = CONFIG.basePipeSpeed;
      this.gapSize = CONFIG.gapStart;
      this.lastSpawn = 0;
      this.scoreSubmittedForRound = false;
      this.player.reset(canvas.width * 0.3, canvas.height * 0.45);
      scoreValue.textContent = '0';

      gameOverOverlay.classList.remove('visible');
      startOverlay.classList.add('visible');
    }

    gameOver() {
      this.state = 'gameover';
      finalScore.textContent = String(this.score);
      gameOverOverlay.classList.add('visible');
      this.haptic('heavy');

      if (!this.scoreSubmittedForRound) {
        this.scoreSubmittedForRound = true;
        void submitScore(this.score);
      }
    }

    spawnPipe() {
      const marginTop = 80;
      const marginBottom = CONFIG.groundHeight + 80;
      const minY = marginTop + this.gapSize / 2;
      const maxY = canvas.height - marginBottom - this.gapSize / 2;
      const gapY = minY + Math.random() * (maxY - minY);

      this.pipes.push(new PipePair(canvas.width + 10, gapY, this.gapSize, CONFIG.pipeWidth));
    }

    applyDifficulty() {
      const speedLevel = Math.floor(this.score / CONFIG.speedIncreaseEvery);
      this.pipeSpeed = Math.min(CONFIG.basePipeSpeed + speedLevel * CONFIG.speedStep, CONFIG.maxPipeSpeed);

      const gapLevel = Math.floor(this.score / CONFIG.gapDecreaseEvery);
      this.gapSize = Math.max(CONFIG.gapStart - gapLevel * CONFIG.gapStep, CONFIG.gapMin);
    }

    update(deltaSec, nowMs) {
      if (this.state !== 'playing') return;

      this.player.update(deltaSec);

      if (nowMs - this.lastSpawn >= CONFIG.spawnInterval) {
        this.spawnPipe();
        this.lastSpawn = nowMs;
      }

      for (const pipe of this.pipes) {
        pipe.update(deltaSec, this.pipeSpeed);

        if (!pipe.scored && pipe.x + pipe.width < this.player.x) {
          pipe.scored = true;
          this.score += 1;
          scoreValue.textContent = String(this.score);
          this.applyDifficulty();
          this.haptic('light');
        }
      }

      this.pipes = this.pipes.filter((p) => !p.isOffscreen());

      const b = this.player.getBounds();
      const hitGround = b.bottom >= canvas.height - CONFIG.groundHeight;
      const hitTop = b.top <= 0;
      const hitPipe = this.pipes.some((pipe) => pipe.collidesWith(b));

      if (hitGround || hitTop || hitPipe) {
        this.gameOver();
      }
    }

    drawBackground() {
      const sky = ctx.createLinearGradient(0, 0, 0, canvas.height);
      sky.addColorStop(0, '#6db6ff');
      sky.addColorStop(0.45, '#8fd0ff');
      sky.addColorStop(1, '#d7f1ff');
      ctx.fillStyle = sky;
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      const sunGradient = ctx.createRadialGradient(292, 80, 14, 292, 80, 58);
      sunGradient.addColorStop(0, 'rgba(255, 240, 180, 0.95)');
      sunGradient.addColorStop(1, 'rgba(255, 240, 180, 0)');
      ctx.fillStyle = sunGradient;
      ctx.beginPath();
      ctx.arc(292, 80, 58, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = 'rgba(255, 255, 255, 0.75)';
      const cloudPuffs = [
        [58, 102, 15],
        [74, 94, 18],
        [94, 102, 15],
        [236, 132, 14],
        [252, 124, 16],
        [270, 132, 14]
      ];
      for (const [cx, cy, r] of cloudPuffs) {
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.fillStyle = '#49a754';
      ctx.fillRect(0, canvas.height - CONFIG.groundHeight, canvas.width, CONFIG.groundHeight);

      ctx.fillStyle = '#6ccf75';
      for (let x = 0; x < canvas.width; x += 24) {
        ctx.fillRect(x, canvas.height - CONFIG.groundHeight, 14, 6);
      }
    }

    render() {
      this.drawBackground();

      for (const pipe of this.pipes) {
        pipe.draw(ctx, canvas.height, CONFIG.groundHeight);
      }

      this.player.draw(ctx);
    }

    loop(timestamp) {
      if (!this.lastTime) this.lastTime = timestamp;
      const deltaSec = Math.min(0.033, (timestamp - this.lastTime) / 1000);
      this.lastTime = timestamp;

      this.update(deltaSec, timestamp);
      this.render();

      requestAnimationFrame((ts) => this.loop(ts));
    }
  }

  new Game();
})();
