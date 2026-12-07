<script lang="ts">
	import { BarChart } from 'echarts/charts';
	import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
	import { init, use, type EChartsType } from 'echarts/core';
	import { SVGRenderer } from 'echarts/renderers';
	import { onMount } from 'svelte';

	use([BarChart, GridComponent, LegendComponent, TooltipComponent, SVGRenderer]);

	let {
		rotulo,
		categorias,
		series,
		suprimidos = [],
		aoClicarCategoria
	}: {
		rotulo: string;
		categorias: string[];
		series: { nome: string; valores: number[] }[];
		/** Categorias com contagem suprimida (1 a 4): o rótulo mostra "< 5". */
		suprimidos?: boolean[];
		aoClicarCategoria?: (indice: number) => void;
	} = $props();

	// O ECharts não resolve oklch nem variáveis CSS. Pares validados para
	// daltonismo contra o fundo do card em cada tema.
	const PALETA = {
		claro: { series: ['#257de0', '#f47230'], texto: '#191919', apoio: '#666666', fundo: '#ffffff' },
		escuro: { series: ['#338ced', '#e76624'], texto: '#efefef', apoio: '#9c9c9c', fundo: '#000f1c' }
	};

	let elemento: HTMLDivElement;
	let grafico = $state.raw<EChartsType>();

	onMount(() => {
		const instancia = init(elemento, undefined, { renderer: 'svg' });
		const observador = new ResizeObserver(() => instancia.resize());
		observador.observe(elemento);
		instancia.on('click', { componentType: 'yAxis' }, (p) => aoClicarCategoria?.(p.dataIndex));
		grafico = instancia;
		return () => {
			observador.disconnect();
			instancia.dispose();
		};
	});

	$effect(() => {
		if (!grafico) return;
		const cor = document.documentElement.classList.contains('dark') ? PALETA.escuro : PALETA.claro;
		const totais = categorias.map((_, i) => series.reduce((soma, s) => soma + s.valores[i], 0));
		// Só a ponta da pilha é arredondada: a última série com valor na linha.
		const ponta = categorias.map((_, i) => series.findLastIndex((s) => s.valores[i] > 0));

		grafico.setOption(
			{
				animation: false,
				textStyle: { fontFamily: 'Montserrat, sans-serif', color: cor.texto },
				tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, confine: true },
				legend: {
					show: series.length > 1,
					left: 0,
					top: 0,
					selectedMode: false,
					textStyle: { color: cor.texto }
				},
				grid: { left: 130, right: 40, top: series.length > 1 ? 32 : 8, bottom: 28 },
				xAxis: {
					type: 'value',
					minInterval: 1,
					axisLabel: { color: cor.apoio },
					splitLine: { lineStyle: { color: cor.apoio, opacity: 0.2 } }
				},
				yAxis: {
					type: 'category',
					inverse: true,
					triggerEvent: !!aoClicarCategoria,
					// Acima das barras: a borda que separa os segmentos cobriria o eixo.
					z: 10,
					data: categorias,
					axisTick: { show: false },
					axisLine: { lineStyle: { color: cor.apoio } },
					axisLabel: {
						color: cor.texto,
						width: 118,
						height: 42,
						overflow: 'break',
						lineOverflow: 'truncate',
						interval: 0
					}
				},
				series: series.map((serie, s) => ({
					name: serie.nome,
					type: 'bar',
					stack: 'total',
					barMaxWidth: 24,
					color: cor.series[s],
					data: serie.valores.map((value, i) => ({
						value,
						itemStyle: {
							borderColor: cor.fundo,
							borderWidth: 1,
							borderRadius: ponta[i] === s ? [0, 4, 4, 0] : 0
						}
					})),
					label: {
						show: s === series.length - 1,
						position: 'right',
						color: cor.texto,
						formatter: (p: { dataIndex: number }) =>
							suprimidos[p.dataIndex] ? '< 5' : String(totais[p.dataIndex])
					}
				}))
			},
			{ notMerge: true }
		);
	});
</script>

<div
	bind:this={elemento}
	role="img"
	aria-label={rotulo}
	class="w-full"
	style:height="{Math.max(160, categorias.length * 40 + 60)}px"
></div>
