/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
      },
      colors: {
        brand: {
          50: '#f1edff',
          100: '#e2d9ff',
          200: '#c7b5ff',
          400: '#9474f0',
          500: '#7955e8',
          600: '#643cd8',
          700: '#4820a8',
        },
        canva: {
          navy: '#080d1b',
          charcoal: '#101522',
          midnight: '#151b32',
          purple: '#4820a8',
          violet: '#7955e8',
          blue: '#399bff',
          cyan: '#20d5e8',
          teal: '#10b9b0',
          magenta: '#c52a9b',
          muted: '#aab3c8',
        },
      },
      boxShadow: {
        card: '0 2px 10px -2px rgba(8, 13, 27, 0.06), 0 1px 3px 0 rgba(8, 13, 27, 0.04)',
        'card-hover': '0 10px 28px -6px rgba(72, 32, 168, 0.14), 0 4px 12px -4px rgba(57, 155, 255, 0.10)',
        glass: '0 24px 64px -16px rgba(4, 7, 18, 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.14)',
        glow: '0 8px 24px -6px rgba(121, 85, 232, 0.42), 0 2px 10px -2px rgba(32, 213, 232, 0.25)',
      },
      borderRadius: {
        xl: '0.875rem',
        '2xl': '1.125rem',
        '3xl': '1.5rem',
      },
    },
  },
  plugins: [],
};
