/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        base: '#05070F',
        panel: '#0B1020',
        cyan: '#00E5FF',
        violet: '#8B5CF6',
        magenta: '#FF3DCB',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        display: ['Space Grotesk', 'Inter', 'sans-serif'],
      },
      boxShadow: {
        glow: '0 0 30px rgba(0, 229, 255, 0.15)',
        glowMagenta: '0 0 30px rgba(255, 61, 203, 0.15)',
      },
      backgroundImage: {
        grid: 'linear-gradient(rgba(0,229,255,0.06) 1px, transparent 1px), linear-gradient(90deg, rgba(0,229,255,0.06) 1px, transparent 1px)',
      },
    },
  },
  plugins: [],
}
