package id.agenticai.studio;

import java.awt.BasicStroke;
import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Cursor;
import java.awt.Dimension;
import java.awt.Font;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.awt.RadialGradientPaint;
import java.awt.RenderingHints;
import java.awt.Stroke;
import java.awt.font.TextAttribute;
import java.awt.geom.RoundRectangle2D;
import java.util.Map;
import javax.swing.BorderFactory;
import javax.swing.JButton;
import javax.swing.JComponent;
import javax.swing.JLabel;
import javax.swing.JPanel;
import javax.swing.border.EmptyBorder;

/**
 * Gaya visual gelap beraksen biru untuk Agentic AI studio (tanpa emoji).
 */
public final class StudioTheme {

    private StudioTheme() {}

    public static final Color BG_BLACK = new Color(0x00, 0x00, 0x00);
    public static final Color GRID_LINE = new Color(47, 123, 255, 20);
    public static final Color PANEL_BG = new Color(0x03, 0x08, 0x0F);
    public static final Color PANEL_ELEVATED = new Color(0x06, 0x0E, 0x1B);
    public static final Color PANEL_BORDER = new Color(47, 123, 255, 62);
    public static final Color PANEL_BORDER_STRONG = new Color(125, 176, 255, 140);
    public static final Color BLUE_MAIN = new Color(0x2F, 0x7B, 0xFF);
    public static final Color BLUE_BRIGHT = new Color(0x7D, 0xB0, 0xFF);
    public static final Color BLUE_GLOW = new Color(47, 123, 255, 42);
    public static final Color TEXT_PRIMARY = new Color(0xF3, 0xF7, 0xFF);
    public static final Color TEXT_SECONDARY = new Color(0x7D, 0x92, 0xB5);
    public static final Color DANGER_SOFT = new Color(0xF7, 0xA8, 0xB8);
    public static final Color DANGER_BG = new Color(247, 168, 184, 31);
    public static final Color DANGER_BORDER = new Color(247, 168, 184, 90);

    public static final Font SANS_400 = new Font(Font.SANS_SERIF, Font.PLAIN, 14);
    public static final Font SANS_500 = SANS_400.deriveFont(
        Map.of(TextAttribute.WEIGHT, TextAttribute.WEIGHT_MEDIUM, TextAttribute.SIZE, 13f)
    );
    public static final Font SANS_600 = SANS_400.deriveFont(
        Map.of(TextAttribute.WEIGHT, TextAttribute.WEIGHT_SEMIBOLD, TextAttribute.SIZE, 15f)
    );
    public static final Font TITLE_600 = SANS_400.deriveFont(
        Map.of(TextAttribute.WEIGHT, TextAttribute.WEIGHT_SEMIBOLD, TextAttribute.SIZE, 18f)
    );
    public static final Font MONO_500 = new Font(Font.MONOSPACED, Font.PLAIN, 13).deriveFont(
        Map.of(TextAttribute.WEIGHT, TextAttribute.WEIGHT_MEDIUM)
    );

    /** Latar belakang hitam #000000 dengan pola kotak halus biru transparan 40x40 px. */
    public static final class GridBackgroundPanel extends JPanel {
        public GridBackgroundPanel() {
            setBackground(BG_BLACK);
            setOpaque(true);
        }

        @Override
        protected void paintComponent(Graphics g) {
            super.paintComponent(g);
            Graphics2D g2 = (Graphics2D) g.create();
            g2.setColor(GRID_LINE);
            int step = 40;
            int w = getWidth();
            int h = getHeight();
            for (int x = 0; x < w; x += step) {
                g2.drawLine(x, 0, x, h);
            }
            for (int y = 0; y < h; y += step) {
                g2.drawLine(0, y, w, y);
            }
            g2.dispose();
        }
    }

    /** Panel sudut membulat dengan border biru tipis dan sorotan opsional. */
    public static class RoundedPanel extends JPanel {
        private final int radius;
        private Color fillColor;
        private Color borderColor;
        private boolean glowActive;

        public RoundedPanel(int radius, Color fillColor, Color borderColor) {
            this.radius = radius;
            this.fillColor = fillColor;
            this.borderColor = borderColor;
            setOpaque(false);
        }

        public void setBorderHighlight(Color border, boolean glow) {
            this.borderColor = border;
            this.glowActive = glow;
            repaint();
        }

        public void setFillColor(Color fill) {
            this.fillColor = fill;
            repaint();
        }

        @Override
        protected void paintComponent(Graphics g) {
            Graphics2D g2 = (Graphics2D) g.create();
            g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            int w = getWidth();
            int h = getHeight();
            if (glowActive) {
                g2.setColor(BLUE_GLOW);
                g2.setStroke(new BasicStroke(3f));
                g2.draw(new RoundRectangle2D.Float(1.5f, 1.5f, w - 3f, h - 3f, radius, radius));
            }
            g2.setColor(fillColor);
            g2.fill(new RoundRectangle2D.Float(1f, 1f, w - 2f, h - 2f, radius, radius));
            g2.setColor(borderColor);
            g2.setStroke(new BasicStroke(1f));
            g2.draw(new RoundRectangle2D.Float(0.5f, 0.5f, w - 1f, h - 1f, radius, radius));
            g2.dispose();
            super.paintComponent(g);
        }
    }

    /** Indikator titik biru bercahaya pada header. */
    public static final class GlowDot extends JComponent {
        public GlowDot() {
            setPreferredSize(new Dimension(18, 18));
            setMinimumSize(new Dimension(18, 18));
            setOpaque(false);
        }

        @Override
        protected void paintComponent(Graphics g) {
            Graphics2D g2 = (Graphics2D) g.create();
            g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            int cx = getWidth() / 2;
            int cy = getHeight() / 2;
            RadialGradientPaint halo = new RadialGradientPaint(
                cx, cy, 9f,
                new float[] {0f, 0.5f, 1f},
                new Color[] {BLUE_BRIGHT, new Color(47, 123, 255, 130), new Color(47, 123, 255, 0)}
            );
            g2.setPaint(halo);
            g2.fillOval(cx - 9, cy - 9, 18, 18);
            g2.setColor(BLUE_BRIGHT);
            g2.fillOval(cx - 5, cy - 5, 10, 10);
            g2.dispose();
        }
    }

    /** Baris garis waktu log kerja dengan garis putus-putus biru vertikal & titik status. */
    public static final class TimelineItemPanel extends JPanel {
        public TimelineItemPanel(StudioModels.LogEntry entry, boolean isLast) {
            setOpaque(false);
            setLayout(new GridBagLayout());

            JComponent gutter = new JComponent() {
                @Override
                protected void paintComponent(Graphics g) {
                    Graphics2D g2 = (Graphics2D) g.create();
                    g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
                    int cx = getWidth() / 2;
                    int dotY = 14;
                    if (!isLast) {
                        Stroke dashed = new BasicStroke(
                            1.8f,
                            BasicStroke.CAP_BUTT,
                            BasicStroke.JOIN_MITER,
                            10f,
                            new float[] {4f, 4f},
                            0f
                        );
                        g2.setStroke(dashed);
                        g2.setColor(new Color(47, 123, 255, 115));
                        g2.drawLine(cx, dotY + 6, cx, getHeight());
                    }
                    if (entry.isError) {
                        // Titik merah muda pucat tanpa cahaya untuk kejadian gagal
                        g2.setColor(DANGER_SOFT);
                        g2.fillOval(cx - 5, dotY - 5, 10, 10);
                    } else {
                        g2.setColor(new Color(47, 123, 255, 90));
                        g2.fillOval(cx - 7, dotY - 7, 14, 14);
                        g2.setColor(BLUE_MAIN);
                        g2.fillOval(cx - 5, dotY - 5, 10, 10);
                    }
                    g2.dispose();
                }
            };
            gutter.setPreferredSize(new Dimension(20, 44));
            gutter.setMinimumSize(new Dimension(20, 44));

            RoundedPanel card = new RoundedPanel(
                12,
                entry.isError ? DANGER_BG : PANEL_ELEVATED,
                entry.isError ? DANGER_BORDER : PANEL_BORDER
            );
            card.setLayout(new BorderLayout(0, 4));
            card.setBorder(new EmptyBorder(8, 12, 8, 12));

            JPanel meta = new JPanel(new java.awt.FlowLayout(java.awt.FlowLayout.LEFT, 8, 0));
            meta.setOpaque(false);
            JLabel timeLbl = new JLabel(entry.time);
            timeLbl.setFont(MONO_500.deriveFont(12f));
            timeLbl.setForeground(TEXT_SECONDARY);

            JLabel agentLbl = new JLabel(entry.agent);
            agentLbl.setFont(MONO_500.deriveFont(12f));
            agentLbl.setForeground(entry.isError ? DANGER_SOFT : BLUE_BRIGHT);

            meta.add(timeLbl);
            meta.add(agentLbl);

            javax.swing.JTextArea msgArea = new javax.swing.JTextArea(entry.message);
            msgArea.setEditable(false);
            msgArea.setLineWrap(true);
            msgArea.setWrapStyleWord(true);
            msgArea.setOpaque(false);
            msgArea.setBorder(BorderFactory.createEmptyBorder());
            msgArea.setFont(SANS_400.deriveFont(13f));
            msgArea.setForeground(TEXT_PRIMARY);

            card.add(meta, BorderLayout.NORTH);
            card.add(msgArea, BorderLayout.CENTER);

            GridBagConstraints gc = new GridBagConstraints();
            gc.gridx = 0;
            gc.gridy = 0;
            gc.fill = GridBagConstraints.VERTICAL;
            gc.weighty = 1.0;
            gc.insets = new Insets(0, 0, 0, 8);
            add(gutter, gc);

            GridBagConstraints cc = new GridBagConstraints();
            cc.gridx = 1;
            cc.gridy = 0;
            cc.weightx = 1.0;
            cc.fill = GridBagConstraints.HORIZONTAL;
            cc.insets = new Insets(0, 0, isLast ? 0 : 10, 0);
            add(card, cc);
        }
    }

    public enum ButtonVariant {
        PRIMARY,
        OUTLINE,
        DANGER_SOFT
    }

    public static JButton createStyledButton(String text, ButtonVariant variant) {
        JButton btn = new JButton(text) {
            @Override
            protected void paintComponent(Graphics g) {
                Graphics2D g2 = (Graphics2D) g.create();
                g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
                Color bg;
                Color border;
                switch (variant) {
                    case PRIMARY -> {
                        bg = isEnabled() ? BLUE_MAIN : new Color(47, 123, 255, 95);
                        border = isEnabled() ? BLUE_BRIGHT : new Color(125, 176, 255, 95);
                    }
                    case DANGER_SOFT -> {
                        bg = isEnabled() ? DANGER_BG : new Color(247, 168, 184, 15);
                        border = isEnabled() ? DANGER_BORDER : new Color(247, 168, 184, 45);
                    }
                    default -> {
                        bg = getModel().isRollover() && isEnabled()
                            ? new Color(47, 123, 255, 36)
                            : new Color(0, 0, 0, 0);
                        border = isEnabled() ? PANEL_BORDER_STRONG : PANEL_BORDER;
                    }
                }
                g2.setColor(bg);
                g2.fill(new RoundRectangle2D.Float(1f, 1f, getWidth() - 2f, getHeight() - 2f, 10f, 10f));
                g2.setColor(border);
                g2.setStroke(new BasicStroke(1f));
                g2.draw(new RoundRectangle2D.Float(0.5f, 0.5f, getWidth() - 1f, getHeight() - 1f, 10f, 10f));
                g2.dispose();
                setForeground(switch (variant) {
                    case PRIMARY -> isEnabled() ? TEXT_PRIMARY : new Color(243, 247, 255, 145);
                    case DANGER_SOFT -> isEnabled() ? DANGER_SOFT : new Color(247, 168, 184, 120);
                    case OUTLINE -> isEnabled() ? BLUE_BRIGHT : new Color(125, 176, 255, 120);
                });
                super.paintComponent(g);
            }
        };
        btn.setContentAreaFilled(false);
        btn.setBorderPainted(false);
        btn.setFocusPainted(true);
        btn.setOpaque(false);
        btn.setCursor(Cursor.getPredefinedCursor(Cursor.HAND_CURSOR));
        btn.setFont(variant == ButtonVariant.PRIMARY ? SANS_600.deriveFont(13f) : SANS_500);
        btn.setForeground(switch (variant) {
            case PRIMARY -> TEXT_PRIMARY;
            case DANGER_SOFT -> DANGER_SOFT;
            case OUTLINE -> BLUE_BRIGHT;
        });
        btn.setBorder(new EmptyBorder(8, 14, 8, 14));
        return btn;
    }
}
