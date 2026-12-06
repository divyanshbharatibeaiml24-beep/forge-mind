/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        cyber: {
          bg: '#040814',
          navy: '#081028',
          card: 'rgba(11, 20, 46, 0.72)',
          cyan: '#00D4FF',
          green: '#00FF88',
          red: '#FF3B6E',
          amber: '#FFA500',
          violet: '#A855F7',
        },
      },
    },
  },
  plugins: [],
}
