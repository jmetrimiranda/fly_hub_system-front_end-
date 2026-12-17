import { Box, Flex, Text, type FlexProps } from "@chakra-ui/react";
import { ShieldCheck } from "lucide-react";
import { BRAND } from "@/lib/brand";

/**
 * Logo da aplicação: o ícone num ladrilho de acento, o nome e o subtítulo.
 *
 * O escudo com o visto é a leitura do produto — a sentinela que confere se a
 * grade de proteção está no lugar. Sidebar e login usam este componente; o
 * `public/favicon.svg` repete o mesmo desenho, porque o navegador não executa
 * React para pintar a aba.
 */
const SIZES = {
  sm: { tile: "36px", icon: 18, nameSize: undefined, nameLineHeight: "1" },
  md: { tile: "40px", icon: 20, nameSize: "lg", nameLineHeight: "1.1" },
} as const;

interface Props extends FlexProps {
  size?: keyof typeof SIZES;
  /** Na tela de login o nome é o título da página; na sidebar, não. */
  asHeading?: boolean;
}

export function BrandMark({ size = "sm", asHeading = false, ...rest }: Props) {
  const s = SIZES[size];

  return (
    <Flex align="center" gap={3} {...rest}>
      <Flex
        align="center"
        justify="center"
        w={s.tile}
        h={s.tile}
        rounded="control"
        bg="accent.solid"
        color="white"
        flexShrink={0}
        aria-hidden="true"
      >
        <ShieldCheck size={s.icon} />
      </Flex>
      <Box minW={0}>
        <Text
          as={asHeading ? "h1" : "p"}
          fontWeight="800"
          letterSpacing="-0.02em"
          lineHeight={s.nameLineHeight}
          fontSize={s.nameSize}
        >
          {BRAND.name}
        </Text>
        {/* Espaçamento menor que o do `label` padrão: em caixa alta, o
            subtítulo inteiro cabe na largura da sidebar sem quebrar. */}
        <Text textStyle="label" fontSize="10px" letterSpacing="0.05em" lineHeight="1.3" mt="2px">
          {BRAND.tagline}
        </Text>
      </Box>
    </Flex>
  );
}
