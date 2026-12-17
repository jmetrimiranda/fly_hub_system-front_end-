# Vídeo de exemplo do modo de teste

A tela Voo tem um botão **Vídeo de teste** que troca o stream do drone por um
arquivo local, em laço. É o que permite demonstrar a aplicação inteira — vídeo,
detecção, HUD, tabela CONEXÃO — sem drone, sem MediaMTX e sem ninguém precisar
saber um comando de ffmpeg.

Coloque o arquivo aqui, com este nome exato:

```text
backend/data/samples/voo-exemplo.mp4
```

Nada além disso. Não há endpoint de upload, não há configuração para editar e
não é preciso reiniciar: o botão está desabilitado enquanto o arquivo não
existir e habilita sozinho assim que ele aparecer.

## O arquivo não vai para o Git

`backend/data/samples/*.mp4` está no `.gitignore`, pela mesma razão dos pesos do
modelo: vídeo é binário grande, e todo clone do repositório pagaria por ele para
sempre. Esta pasta e este README são versionados; o vídeo é de cada máquina.

## Que vídeo usar

Qualquer `.mp4` que o OpenCV abra — H.264 é o caso comum e funciona. Um trecho
de inspeção real é o ideal: é o que faz a demonstração parecer o que a
plataforma faz de verdade.

- **Duração:** 20 a 60 s bastam. O leitor recomeça o arquivo sozinho ao chegar
  ao fim, sem piscar "sem sinal".
- **Resolução:** a mesma do drone (960×720 no M4TD) mantém a tabela CONEXÃO
  parecida com a de um voo.
- **Taxa:** o leitor respeita o FPS declarado no arquivo. Um vídeo sem taxa
  utilizável no contêiner é exibido a 30 fps.

O protótipo M4TD ([`flyhub_connecting`, commit `9e6b6d7`](https://github.com/jmetrimiranda/flyhub_connecting/tree/9e6b6d7)) **não** traz
vídeo de amostra — foi verificado. O que veio de lá foi o
`scripts/fake_stream.sh`, que publica um vídeo no MediaMTX: serve para testar o
caminho do stream na máquina de desenvolvimento, não substitui este modo.

Para ver o modelo `Desprotegido` desenhando caixas, o vídeo precisa ter trecho
de correia **sem** a grade de proteção. Um recorte do voo
`data/raw/videos/DJI_20260924111101_0001_V.mp4` do repositório do modelo serve
(as 11 falhas encenadas ficam entre os quadros 360 e 1440, de 12 a 48 s a
29,97 fps). Mas é o mesmo voo do treino: o recorte prova que a cadeia funciona,
não mede o modelo.

```bash
# 🖥️ HOST: 40 s a partir dos 10 s, H.264, sem áudio
ffmpeg -ss 10 -i DJI_20260924111101_0001_V.mp4 -t 40 -an -c:v libx264 \
       -preset veryfast -crf 23 -pix_fmt yuv420p voo-exemplo.mp4
```

## O que o modo de teste não faz

- **Não coleta.** O `preflight` recusa iniciar coleta com o modo ligado. Um
  dataset gerado do vídeo de exemplo entraria no banco indistinguível de uma
  coleta real e acabaria em treinamento.
- **Não sobrevive a um reinício com o drone no ar.** Ligado é ligado até você
  desligar, mesmo com o stream real transmitindo. Mas subir o backend com o modo
  ativo e o drone publicando significa resíduo de outra sessão: aí ele sai do
  modo de teste e o log registra.
- **Não muda a cadeia de inferência.** O detector, a sobreposição, o HUD e o
  MJPEG são exatamente os mesmos. O que troca é só de onde o quadro veio.

A documentação completa está em [`docs/flight.md`](../../../docs/flight.md), na
seção *Modo de teste*.
