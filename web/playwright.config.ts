import { defineConfig } from '@playwright/test';

// Headless não usa tela. Herdando DISPLAY/WAYLAND_DISPLAY de uma sessão gráfica com a
// tela apagada, o Chrome para o requestAnimationFrame e todo clique trava. Tirar daqui
// vale também para selector.cjs e pessoa-juridica.cjs, que o spec roda como processos.
delete process.env.DISPLAY;
delete process.env.WAYLAND_DISPLAY;

export default defineConfig({
	testDir: '../tests/browser',
	testMatch: 'frontend.spec.cjs',
	workers: 1,
	// Um spec só: sem isto o --shard do CI divide por arquivo e a parte 2 sai vazia.
	fullyParallel: true,
	// Só no CI: teste que passa na 2ª tentativa sai como "flaky" no relatório.
	retries: process.env.CI ? 1 : 0,
	// test.only esquecido no CI reprova, em vez de rodar só o teste focado.
	forbidOnly: !!process.env.CI,
	timeout: 45_000,
	use: {
		baseURL: 'http://127.0.0.1:5302',
		launchOptions: {
			executablePath: process.env.CHROME_PATH || '/usr/bin/google-chrome',
			args: ['--no-sandbox']
		}
	},
	webServer: {
		command: 'npm run dev -- --host 127.0.0.1 --port 5302 --strictPort',
		url: 'http://127.0.0.1:5302/login',
		env: { PUBLIC_API_URL: 'http://127.0.0.1:5302' },
		timeout: 120_000,
		reuseExistingServer: false
	}
});
