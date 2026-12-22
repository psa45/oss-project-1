
"""종스크롤 슈팅 게임. 실행: python main.py"""
import random
import sys

import pygame

from settings import (
    WEAPON_DROP_CHANCE, MAX_WEAPON_LEVEL,
    WIDTH, HEIGHT, FPS, TITLE, HIGHSCORE_FILE,
    FIRE_INTERVAL_MS, ENEMY_SPAWN_MS, START_LIVES, SCORE_PER_ENEMY,
    WHITE, YELLOW, RED, HUD_SHADE, GAME_OVER_SHADE,
)
from entities import Background, Player, Enemy, WeaponItem

SPAWN_ENEMY = pygame.USEREVENT + 1  # 적을 하나 만들 때가 됐다는 타이머 이벤트


def load_high_score():
    """HIGHSCORE_FILE 에서 최고 점수를 읽어 돌려준다."""
    try:
        with open(HIGHSCORE_FILE, "r", encoding="utf-8") as file:
            return int(file.read().strip())
    except (FileNotFoundError, ValueError):
        return 0


def save_high_score(score):
    """최고 점수를 HIGHSCORE_FILE 에 저장한다."""
    with open(HIGHSCORE_FILE, "w", encoding="utf-8") as file:
        file.write(str(score))


class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption(TITLE)
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 32)
        self.big_font = pygame.font.Font(None, 72)
        pygame.time.set_timer(SPAWN_ENEMY, ENEMY_SPAWN_MS)
        self.background = Background()

        # 밝은 배경 위에서도 글자가 보이도록 깔아 줄 반투명 어두운 막
        self.hud_shade = pygame.Surface((WIDTH, 100), pygame.SRCALPHA)
        self.hud_shade.fill(HUD_SHADE)
        self.dark_shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)  # 시작·게임 오버 화면용
        self.dark_shade.fill(GAME_OVER_SHADE)

        self.high_score = load_high_score()
        self.running = True
        self.on_title = True  # True 면 시작 화면, SPACE 를 누르면 False 가 되며 게임 시작
        self.reset()

    def reset(self):
        """새 판을 시작한다. 스프라이트·점수·생명을 처음 상태로 되돌린다."""
        self.all_sprites = pygame.sprite.Group()  # 화면에 그릴 모든 스프라이트
        self.items = pygame.sprite.Group()
        self.bullets = pygame.sprite.Group()
        self.enemies = pygame.sprite.Group()

        self.player = Player()
        self.all_sprites.add(self.player)

        self.next_shot_ms = 0
        self.play_frames = 0
        self.score = 0
        self.lives = START_LIVES
        self.game_over = False
        self.paused = False

        self.speed_level = 0
        self.speedup_until = 0

    # ---------------- 입력 ----------------
    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False

            elif self.on_title:
                self.handle_title_event(event)  # 시작 화면 입력은 여기서만 처리

            elif event.type == SPAWN_ENEMY and not self.game_over and not self.is_speedup_paused():
                enemy = Enemy()
                enemy.speed += self.speed_level
                self.enemies.add(enemy)
                self.all_sprites.add(enemy)

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False

                if event.key == pygame.K_p and not self.game_over:
                    self.paused = not self.paused

                elif event.key in (pygame.K_r, pygame.K_t) and self.game_over:
                    self.on_title = event.key == pygame.K_t
                    self.reset()

    def handle_title_event(self, event):
        """시작 화면의 입력: SPACE 면 새 판 시작, ESC 면 종료. (적 생성·발사 없음)"""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_SPACE:
                self.on_title = False
                self.reset()
            elif event.key == pygame.K_ESCAPE:
                self.running = False

    # ---------------- 갱신 ----------------
    def try_shoot(self):
        if self.game_over:
            return

        now = pygame.time.get_ticks()
        if now < self.next_shot_ms:
            return

        bullets = self.player.shoot()
        self.bullets.add(*bullets)
        self.all_sprites.add(*bullets)
        self.next_shot_ms = now + FIRE_INTERVAL_MS

    def update(self):
        if self.game_over or self.paused or self.is_speedup_paused():
            return  # 게임 오버나 일시 정지 중에는 화면(배경 포함)을 멈춘다.

        self.background.update()

        if self.on_title:
            return  # 시작 화면에서는 배경만 흐른다.

        self.play_frames += 1

        keys = pygame.key.get_pressed()
        self.player.update(keys)

        if keys[pygame.K_SPACE]:
            self.try_shoot()

        self.bullets.update()
        self.enemies.update()
        self.items.update()

        # 무기 아이템을 획득하면 무기 레벨을 올린다.
        collected_items = pygame.sprite.spritecollide(self.player, self.items, True)

        for item in collected_items:
            if self.player.weapon_level < MAX_WEAPON_LEVEL:
                self.player.weapon_level += 1

        # 총알과 적이 부딪히면 둘 다 없애고 점수를 더한다.
        hits = pygame.sprite.groupcollide(self.bullets, self.enemies, True, True)

        for bullet, enemies in hits.items():
            self.score += len(enemies) * SCORE_PER_ENEMY

            for enemy in enemies:
                if random.random() < WEAPON_DROP_CHANCE:
                    item = WeaponItem(enemy.rect.centerx, enemy.rect.centery)
                    self.items.add(item)
                    self.all_sprites.add(item)

        # 적이 플레이어에 닿으면 적을 없애고 생명을 줄인다.
        hits = pygame.sprite.spritecollide(self.player, self.enemies, True)
        self.lives -= len(hits)

        if hits:
            self.player.weapon_level = max(1, self.player.weapon_level - 1)

        # 화면 아래로 지나간 적은 없앤다.
        for enemy in list(self.enemies):
            if enemy.rect.top > HEIGHT:
                enemy.kill()
                self.lives -= 1

        # 생명이 0 이하가 되면 게임 오버 처리한다.
        if self.lives <= 0:
            self.lives = 0
            self.end_game()

        # 점수가 100점씩 올라갈 때마다 적의 속도를 높인다.
        if not self.game_over:
            new_level = self.score // 100
            if new_level > self.speed_level:
                self.speed_level = new_level
                self.speedup_until = pygame.time.get_ticks() + 1500

    def save_current_high_score(self):
        """현재 점수가 최고 점수보다 높으면 저장한다."""
        if self.score > self.high_score:
            self.high_score = self.score
            save_high_score(self.high_score)

    def end_game(self):
        """게임 오버 처리."""
        self.game_over = True
        self.save_current_high_score()

    # ---------------- 그리기 ----------------
    def draw_text(self, text, font, color, **position):
        """글자를 화면에 그린다. 예: self.draw_text("Hi", self.font, WHITE, center=(240, 320))"""
        surface = font.render(text, True, color)
        self.screen.blit(surface, surface.get_rect(**position))

    def draw(self):
        self.background.draw(self.screen)

        if self.on_title:
            self.draw_title()
            pygame.display.flip()
            return

        self.all_sprites.draw(self.screen)

        if self.game_over:
            self.screen.blit(self.dark_shade, (0, 0))  # 게임 오버 글자가 잘 보이게

        self.screen.blit(self.hud_shade, (0, 0))  # 점수·생명 글자 뒤 어두운 띠

        self.draw_text(
            f"LIVES: {self.lives}", self.font, WHITE,
            topright=(WIDTH - 10, 10)
        )
        self.draw_text(
            f"SCORE: {self.score}", self.font, WHITE,
            topleft=(10, 10)
        )
        self.draw_text(
            f"WEAPON: LV.{self.player.weapon_level}", self.font, WHITE,
            topleft=(10, 40)
        )
        self.draw_text(
            f"TIME: {self.play_frames // FPS}s", self.font, WHITE,
            topleft=(10, 70)
        )

        if self.game_over:
            self.draw_game_over()

        if self.paused:
            self.screen.blit(self.dark_shade, (0, 0))
            self.draw_text(
                "PAUSED",
                self.big_font,
                YELLOW,
                center=(WIDTH // 2, HEIGHT // 2 - 20)
            )
            self.draw_text(
                "Press P to resume",
                self.font,
                WHITE,
                center=(WIDTH // 2, HEIGHT // 2 + 30)
            )

        if self.is_speedup_paused():
            self.screen.blit(self.dark_shade, (0, 0))
            self.draw_text(
                "SPEED UP!",
                self.big_font,
                YELLOW,
                center=(WIDTH // 2, HEIGHT // 2)
            )

        pygame.display.flip()

    def draw_title(self):
        """시작 화면: 게임 이름, 플레이어 그림, 조작 안내, 깜빡이는 시작 안내."""
        cx = WIDTH // 2
        self.screen.blit(self.dark_shade, (0, 0))
        self.draw_text(TITLE, self.big_font, YELLOW, center=(cx, 150))
        self.screen.blit(self.player.image, self.player.image.get_rect(center=(cx, 270)))

        controls = (
            "ARROW KEYS : Move",
            "SPACE : Shoot",
            "R : Restart",
            "ESC : Quit"
        )

        for i, line in enumerate(controls):
            self.draw_text(line, self.font, WHITE, center=(cx, 370 + i * 34))

        if pygame.time.get_ticks() // 500 % 2 == 0:  # 0.5초마다 깜빡임
            self.draw_text("Press SPACE to start", self.font, YELLOW, center=(cx, 540))

    def draw_game_over(self):
        """게임 오버 화면. self.game_over 가 True 일 때 draw() 가 부른다."""
        gameover_font = pygame.font.Font(None, 77)

        self.draw_text(
            "GAME OVER",
            gameover_font,
            YELLOW,
            center=(WIDTH // 2, HEIGHT // 2 - 50)
        )

        self.draw_text(
            f"SCORE: {self.score}",
            self.font,
            WHITE,
            center=(WIDTH // 2, HEIGHT // 2 + 10)
        )

        self.draw_text(
            f"HIGH SCORE: {self.high_score}",
            self.font,
            WHITE,
            center=(WIDTH // 2, HEIGHT // 2 + 60)
        )

        self.draw_text(
            "Press R to Restart",
            self.font,
            RED,
            center=(WIDTH // 2, HEIGHT // 2 + 110)
        )

    # ---------------- 게임 루프 ----------------
    def step(self):
        """한 프레임: 입력 → 갱신 → 그리기."""
        self.handle_events()
        self.update()
        self.draw()

    def run(self):
        while self.running:
            self.clock.tick(FPS)
            self.step()

        self.save_current_high_score()
        pygame.quit()

    def is_speedup_paused(self):
        return pygame.time.get_ticks() < self.speedup_until


if __name__ == "__main__":
    Game().run()
    sys.exit()
