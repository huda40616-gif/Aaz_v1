package id.agenticai.studio;

import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.FlowLayout;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.awt.Toolkit;
import java.awt.datatransfer.StringSelection;
import java.awt.event.ActionEvent;
import java.awt.event.ComponentAdapter;
import java.awt.event.ComponentEvent;
import java.awt.event.KeyEvent;
import java.awt.event.WindowAdapter;
import java.awt.event.WindowEvent;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.LocalTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import javax.swing.AbstractAction;
import javax.swing.BorderFactory;
import javax.swing.Box;
import javax.swing.BoxLayout;
import javax.swing.JButton;
import javax.swing.JCheckBox;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JPanel;
import javax.swing.JScrollPane;
import javax.swing.JTextArea;
import javax.swing.JTextField;
import javax.swing.KeyStroke;
import javax.swing.SwingUtilities;
import javax.swing.Timer;
import javax.swing.border.EmptyBorder;

/**
 * Antarmuka utama Java Swing untuk "Agentic AI studio".
 * Seluruh state disimpan di memori selama aplikasi terbuka (tanpa penyimpanan persisten).
 */
public final class AgenticStudioApp extends JFrame {

    private static final DateTimeFormatter CLOCK_FMT = DateTimeFormatter.ofPattern("HH:mm:ss");

    private final PythonBridgeClient bridgeClient;
    private final List<StudioModels.AgentItem> agents = StudioModels.createDefaultAgents();
    private final List<StudioModels.LogEntry> logs = new ArrayList<>();
    private final List<StudioModels.StepChipData> stepChips = new ArrayList<>();

    private StudioModels.ExecutionMode mode = StudioModels.ExecutionMode.MULTI;
    private boolean isRunning = false;
    private String activeRunId = null;
    private StudioModels.CancellationToken activeToken = null;
    private long runStartNano = 0L;
    private long totalElapsedMs = 0L;
    private String finalResultText = "";

    // Komponen Header
    private final JLabel headerStatusLabel = new JLabel("Siap");
    private final StudioTheme.RoundedPanel headerStatusPill =
        new StudioTheme.RoundedPanel(999, new Color(47, 123, 255, 31), new Color(125, 176, 255, 72));
    private final JLabel headerFeedbackLabel = new JLabel("");
    private JButton modeZeroBtn;
    private JButton modeMultiBtn;

    // Komponen Panel Agen (Kiri)
    private StudioTheme.RoundedPanel agentsPanel;
    private final JLabel zeroModeNoticeLabel = new JLabel(
        "<html>Mode Zero agent aktif: agen tidak dipakai. Tujuan akan dikirim langsung ke model tanpa agen perantara.</html>"
    );
    private final JPanel agentListContainer = new JPanel();
    private StudioTheme.RoundedPanel addAgentFormPanel;
    private final JTextField newAgentNameField = new JTextField();
    private final JTextField newAgentRoleField = new JTextField();
    private JButton addAgentBtn;

    // Komponen Panel Log & Hasil (Kanan)
    private final JLabel totalTimerLabel = new JLabel("00.0 dtk");
    private final JPanel timelineContainer = new JPanel();
    private JScrollPane logScrollPane;
    private final JPanel stepChipsContainer = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 8));
    private JScrollPane stepChipsScrollPane;
    private final JTextArea resultTextArea = new JTextArea();
    private final JLabel copyFeedbackLabel = new JLabel("");
    private JButton copyResultBtn;

    // Komponen Panel Bawah (Tujuan)
    private final JTextArea goalInputArea = new JTextArea(4, 40);
    private JButton stopBtn;
    private JButton clearBtn;
    private JButton runBtn;

    // Tata letak responsif dua kolom <-> satu kolom & layar pendek/landscape
    private final JPanel workspaceGridPanel = new JPanel(new GridBagLayout());
    private final JPanel rightStackPanel = new JPanel(new GridBagLayout());
    private StudioTheme.RoundedPanel logPanel;
    private StudioTheme.RoundedPanel resultPanel;
    private boolean singleColumnLayout = false;
    private int agentsMaxHeight = 620;

    // Timer UI 100ms
    private final Timer uiTickTimer;

    public AgenticStudioApp(Path backendScriptPath) {
        super("Agentic AI studio");
        this.bridgeClient = new PythonBridgeClient(backendScriptPath);
        this.uiTickTimer = new Timer(100, e -> onTimerTick());

        setDefaultCloseOperation(JFrame.DISPOSE_ON_CLOSE);
        setMinimumSize(new Dimension(520, 480));
        setPreferredSize(new Dimension(1280, 820));

        buildUi();
        syncAgentInitialStatuses();
        renderAgents();
        renderLogs();
        renderResultAndChips();
        updateControlsState();

        addWindowListener(new WindowAdapter() {
            @Override
            public void windowClosed(WindowEvent e) {
                uiTickTimer.stop();
                if (activeToken != null && activeRunId != null) {
                    bridgeClient.cancelRun(activeRunId, activeToken);
                }
                bridgeClient.shutdown();
            }
        });

        pack();
        setLocationRelativeTo(null);
    }

    private void buildUi() {
        StudioTheme.GridBackgroundPanel root = new StudioTheme.GridBackgroundPanel();
        root.setLayout(new BorderLayout(0, 14));
        root.setBorder(new EmptyBorder(16, 16, 16, 16));

        root.add(buildHeaderPanel(), BorderLayout.NORTH);
        root.add(buildWorkspaceArea(), BorderLayout.CENTER);
        root.add(buildPromptPanel(), BorderLayout.SOUTH);

        setContentPane(root);

        addComponentListener(new ComponentAdapter() {
            @Override
            public void componentResized(ComponentEvent e) {
                int w = getWidth();
                int h = getHeight();
                boolean narrow = w <= 820;
                int nextMaxH = (w > h && h <= 540) ? 180 : (h <= 700 ? 240 : 620);
                if (narrow != singleColumnLayout || nextMaxH != agentsMaxHeight) {
                    singleColumnLayout = narrow;
                    agentsMaxHeight = nextMaxH;
                    relayoutWorkspaceGrid();
                }
            }
        });
    }

    private JPanel buildHeaderPanel() {
        StudioTheme.RoundedPanel header = new StudioTheme.RoundedPanel(16, StudioTheme.PANEL_BG, StudioTheme.PANEL_BORDER);
        header.setLayout(new BorderLayout(12, 6));
        header.setBorder(new EmptyBorder(12, 16, 12, 16));

        JPanel leftGroup = new JPanel(new FlowLayout(FlowLayout.LEFT, 10, 2));
        leftGroup.setOpaque(false);
        leftGroup.add(new StudioTheme.GlowDot());

        JLabel title = new JLabel("Agentic AI studio");
        title.setFont(StudioTheme.TITLE_600);
        title.setForeground(StudioTheme.TEXT_PRIMARY);
        leftGroup.add(title);

        headerStatusLabel.setFont(StudioTheme.SANS_500.deriveFont(12f));
        headerStatusLabel.setForeground(StudioTheme.BLUE_BRIGHT);
        headerStatusPill.setLayout(new BorderLayout());
        headerStatusPill.setBorder(new EmptyBorder(3, 10, 3, 10));
        headerStatusPill.add(headerStatusLabel, BorderLayout.CENTER);
        leftGroup.add(headerStatusPill);

        StudioTheme.RoundedPanel segmented = new StudioTheme.RoundedPanel(12, StudioTheme.PANEL_ELEVATED, StudioTheme.PANEL_BORDER);
        segmented.setLayout(new FlowLayout(FlowLayout.LEFT, 3, 3));
        modeZeroBtn = createModeButton("Zero agent", StudioModels.ExecutionMode.ZERO);
        modeMultiBtn = createModeButton("Multi agent", StudioModels.ExecutionMode.MULTI);
        segmented.add(modeZeroBtn);
        segmented.add(modeMultiBtn);

        JPanel topRow = new JPanel(new BorderLayout(12, 8));
        topRow.setOpaque(false);
        topRow.add(leftGroup, BorderLayout.WEST);
        topRow.add(segmented, BorderLayout.EAST);

        headerFeedbackLabel.setFont(StudioTheme.SANS_500.deriveFont(12f));
        headerFeedbackLabel.setForeground(StudioTheme.DANGER_SOFT);

        header.add(topRow, BorderLayout.CENTER);
        header.add(headerFeedbackLabel, BorderLayout.SOUTH);
        return header;
    }

    private JButton createModeButton(String text, StudioModels.ExecutionMode targetMode) {
        JButton btn = StudioTheme.createStyledButton(text, StudioTheme.ButtonVariant.OUTLINE);
        btn.setBorder(new EmptyBorder(6, 14, 6, 14));
        btn.addActionListener(e -> switchMode(targetMode));
        return btn;
    }

    private JPanel buildWorkspaceArea() {
        agentsPanel = buildAgentsPanel();
        logPanel = buildLogPanel();
        resultPanel = buildResultPanel();

        rightStackPanel.setOpaque(false);
        GridBagConstraints rc = new GridBagConstraints();
        rc.gridx = 0;
        rc.weightx = 1.0;
        rc.fill = GridBagConstraints.BOTH;

        rc.gridy = 0;
        rc.weighty = 0.48;
        rc.insets = new Insets(0, 0, 14, 0);
        rightStackPanel.add(logPanel, rc);

        rc.gridy = 1;
        rc.weighty = 0.52;
        rc.insets = new Insets(0, 0, 0, 0);
        rightStackPanel.add(resultPanel, rc);

        workspaceGridPanel.setOpaque(false);
        relayoutWorkspaceGrid();
        return workspaceGridPanel;
    }

    private void relayoutWorkspaceGrid() {
        workspaceGridPanel.removeAll();
        GridBagConstraints gbc = new GridBagConstraints();
        agentsPanel.setMaximumSize(new Dimension(Integer.MAX_VALUE, agentsMaxHeight));
        if (singleColumnLayout) {
            agentsPanel.setPreferredSize(new Dimension(480, Math.min(260, agentsMaxHeight)));
            agentsPanel.setMinimumSize(new Dimension(240, Math.min(160, agentsMaxHeight)));

            gbc.gridx = 0;
            gbc.gridy = 0;
            gbc.weightx = 1.0;
            gbc.weighty = 0.36;
            gbc.fill = GridBagConstraints.BOTH;
            gbc.insets = new Insets(0, 0, 14, 0);
            workspaceGridPanel.add(agentsPanel, gbc);

            gbc.gridy = 1;
            gbc.weighty = 0.64;
            gbc.insets = new Insets(0, 0, 0, 0);
            workspaceGridPanel.add(rightStackPanel, gbc);
        } else {
            int prefH = Math.min(460, agentsMaxHeight);
            agentsPanel.setPreferredSize(new Dimension(300, prefH));
            agentsPanel.setMinimumSize(new Dimension(290, Math.min(180, agentsMaxHeight)));

            gbc.gridx = 0;
            gbc.gridy = 0;
            gbc.weightx = 0.0;
            gbc.weighty = 1.0;
            gbc.fill = GridBagConstraints.BOTH;
            gbc.insets = new Insets(0, 0, 0, 14);
            workspaceGridPanel.add(agentsPanel, gbc);

            gbc.gridx = 1;
            gbc.weightx = 1.0;
            gbc.insets = new Insets(0, 0, 0, 0);
            workspaceGridPanel.add(rightStackPanel, gbc);
        }
        int scrollCap = (agentsMaxHeight <= 180) ? 140 : (agentsMaxHeight <= 240 ? 190 : 340);
        if (logScrollPane != null) {
            logScrollPane.setPreferredSize(new Dimension(320, scrollCap));
        }
        workspaceGridPanel.revalidate();
        workspaceGridPanel.repaint();
    }

    private StudioTheme.RoundedPanel buildAgentsPanel() {
        StudioTheme.RoundedPanel panel = new StudioTheme.RoundedPanel(16, StudioTheme.PANEL_BG, StudioTheme.PANEL_BORDER);
        panel.setLayout(new BorderLayout(0, 10));
        panel.setBorder(new EmptyBorder(14, 14, 14, 14));

        JLabel title = new JLabel("Daftar agen");
        title.setFont(StudioTheme.SANS_600);
        title.setForeground(StudioTheme.TEXT_PRIMARY);

        zeroModeNoticeLabel.setFont(StudioTheme.SANS_400.deriveFont(12.5f));
        zeroModeNoticeLabel.setForeground(StudioTheme.TEXT_SECONDARY);
        zeroModeNoticeLabel.setBorder(BorderFactory.createCompoundBorder(
            BorderFactory.createDashedBorder(new Color(125, 176, 255, 90), 4, 4),
            new EmptyBorder(8, 10, 8, 10)
        ));
        zeroModeNoticeLabel.setVisible(false);

        JPanel topBox = new JPanel();
        topBox.setOpaque(false);
        topBox.setLayout(new BoxLayout(topBox, BoxLayout.Y_AXIS));
        title.setAlignmentX(LEFT_ALIGNMENT);
        zeroModeNoticeLabel.setAlignmentX(LEFT_ALIGNMENT);
        topBox.add(title);
        topBox.add(Box.createVerticalStrut(8));
        topBox.add(zeroModeNoticeLabel);

        agentListContainer.setOpaque(false);
        agentListContainer.setLayout(new BoxLayout(agentListContainer, BoxLayout.Y_AXIS));

        addAgentFormPanel = buildAddAgentForm();

        JPanel scrollContent = new JPanel();
        scrollContent.setOpaque(false);
        scrollContent.setLayout(new BoxLayout(scrollContent, BoxLayout.Y_AXIS));
        agentListContainer.setAlignmentX(LEFT_ALIGNMENT);
        addAgentFormPanel.setAlignmentX(LEFT_ALIGNMENT);
        scrollContent.add(agentListContainer);
        scrollContent.add(Box.createVerticalStrut(10));
        scrollContent.add(addAgentFormPanel);

        JScrollPane scroll = new JScrollPane(scrollContent);
        scroll.setOpaque(false);
        scroll.getViewport().setOpaque(false);
        scroll.setBorder(BorderFactory.createEmptyBorder());
        scroll.getVerticalScrollBar().setUnitIncrement(16);

        panel.add(topBox, BorderLayout.NORTH);
        panel.add(scroll, BorderLayout.CENTER);
        return panel;
    }

    private StudioTheme.RoundedPanel buildAddAgentForm() {
        StudioTheme.RoundedPanel form = new StudioTheme.RoundedPanel(12, StudioTheme.PANEL_ELEVATED, StudioTheme.PANEL_BORDER);
        form.setLayout(new BoxLayout(form, BoxLayout.Y_AXIS));
        form.setBorder(new EmptyBorder(10, 10, 10, 10));

        JLabel heading = new JLabel("Tambah agen");
        heading.setFont(StudioTheme.SANS_600.deriveFont(13f));
        heading.setForeground(StudioTheme.BLUE_BRIGHT);
        heading.setAlignmentX(LEFT_ALIGNMENT);

        styleTextField(newAgentNameField, "Nama agen (contoh: Penganalisis)");
        styleTextField(newAgentRoleField, "Peran satu kalimat");

        addAgentBtn = StudioTheme.createStyledButton("Tambah agen", StudioTheme.ButtonVariant.OUTLINE);
        addAgentBtn.setAlignmentX(LEFT_ALIGNMENT);
        addAgentBtn.addActionListener(e -> handleAddAgent());

        form.add(heading);
        form.add(Box.createVerticalStrut(6));
        form.add(labelSmall("Nama agen"));
        form.add(newAgentNameField);
        form.add(Box.createVerticalStrut(6));
        form.add(labelSmall("Peran (satu kalimat)"));
        form.add(newAgentRoleField);
        form.add(Box.createVerticalStrut(8));
        form.add(addAgentBtn);
        return form;
    }

    private JLabel labelSmall(String text) {
        JLabel lbl = new JLabel(text);
        lbl.setFont(StudioTheme.SANS_500.deriveFont(12f));
        lbl.setForeground(StudioTheme.TEXT_SECONDARY);
        lbl.setAlignmentX(LEFT_ALIGNMENT);
        return lbl;
    }

    private void styleTextField(JTextField field, String tooltip) {
        field.setBackground(StudioTheme.PANEL_BG);
        field.setForeground(StudioTheme.TEXT_PRIMARY);
        field.setCaretColor(StudioTheme.BLUE_BRIGHT);
        field.setFont(StudioTheme.SANS_400.deriveFont(13f));
        field.setToolTipText(tooltip);
        field.setBorder(BorderFactory.createCompoundBorder(
            new javax.swing.border.LineBorder(StudioTheme.PANEL_BORDER, 1, true),
            new EmptyBorder(6, 8, 6, 8)
        ));
        field.setMaximumSize(new Dimension(Integer.MAX_VALUE, 34));
        field.setAlignmentX(LEFT_ALIGNMENT);
    }

    private StudioTheme.RoundedPanel buildLogPanel() {
        StudioTheme.RoundedPanel panel = new StudioTheme.RoundedPanel(16, StudioTheme.PANEL_BG, StudioTheme.PANEL_BORDER);
        panel.setLayout(new BorderLayout(0, 10));
        panel.setBorder(new EmptyBorder(14, 14, 14, 14));

        JPanel headerRow = new JPanel(new BorderLayout());
        headerRow.setOpaque(false);
        JLabel title = new JLabel("Log kerja");
        title.setFont(StudioTheme.SANS_600);
        title.setForeground(StudioTheme.TEXT_PRIMARY);

        totalTimerLabel.setFont(StudioTheme.MONO_500);
        totalTimerLabel.setForeground(StudioTheme.BLUE_BRIGHT);
        headerRow.add(title, BorderLayout.WEST);
        headerRow.add(totalTimerLabel, BorderLayout.EAST);

        timelineContainer.setOpaque(false);
        timelineContainer.setLayout(new BoxLayout(timelineContainer, BoxLayout.Y_AXIS));

        logScrollPane = new JScrollPane(timelineContainer);
        logScrollPane.setOpaque(false);
        logScrollPane.getViewport().setOpaque(false);
        logScrollPane.setBorder(BorderFactory.createEmptyBorder());
        logScrollPane.getVerticalScrollBar().setUnitIncrement(16);

        panel.add(headerRow, BorderLayout.NORTH);
        panel.add(logScrollPane, BorderLayout.CENTER);
        return panel;
    }

    private StudioTheme.RoundedPanel buildResultPanel() {
        StudioTheme.RoundedPanel panel = new StudioTheme.RoundedPanel(16, StudioTheme.PANEL_BG, StudioTheme.PANEL_BORDER);
        panel.setLayout(new BorderLayout(0, 10));
        panel.setBorder(new EmptyBorder(14, 14, 14, 14));

        JPanel headerRow = new JPanel(new BorderLayout(8, 0));
        headerRow.setOpaque(false);
        JLabel title = new JLabel("Hasil");
        title.setFont(StudioTheme.SANS_600);
        title.setForeground(StudioTheme.TEXT_PRIMARY);

        JPanel rightActions = new JPanel(new FlowLayout(FlowLayout.RIGHT, 8, 0));
        rightActions.setOpaque(false);
        copyFeedbackLabel.setFont(StudioTheme.SANS_500.deriveFont(12f));
        copyFeedbackLabel.setForeground(StudioTheme.BLUE_BRIGHT);

        copyResultBtn = StudioTheme.createStyledButton("Salin hasil", StudioTheme.ButtonVariant.OUTLINE);
        copyResultBtn.setBorder(new EmptyBorder(5, 10, 5, 10));
        copyResultBtn.addActionListener(e -> handleCopyResult());
        rightActions.add(copyFeedbackLabel);
        rightActions.add(copyResultBtn);

        headerRow.add(title, BorderLayout.WEST);
        headerRow.add(rightActions, BorderLayout.EAST);

        stepChipsContainer.setOpaque(false);
        stepChipsScrollPane = new JScrollPane(
            stepChipsContainer,
            JScrollPane.VERTICAL_SCROLLBAR_NEVER,
            JScrollPane.HORIZONTAL_SCROLLBAR_AS_NEEDED
        );
        stepChipsScrollPane.setOpaque(false);
        stepChipsScrollPane.getViewport().setOpaque(false);
        stepChipsScrollPane.setBorder(BorderFactory.createEmptyBorder());
        stepChipsScrollPane.getHorizontalScrollBar().setUnitIncrement(16);
        stepChipsScrollPane.setPreferredSize(new Dimension(200, 118));
        stepChipsScrollPane.setVisible(false);

        resultTextArea.setEditable(false);
        resultTextArea.setLineWrap(true);
        resultTextArea.setWrapStyleWord(true);
        resultTextArea.setBackground(StudioTheme.PANEL_ELEVATED);
        resultTextArea.setForeground(StudioTheme.TEXT_PRIMARY);
        resultTextArea.setFont(StudioTheme.SANS_400);
        resultTextArea.setBorder(new EmptyBorder(10, 12, 10, 12));

        JScrollPane resultScroll = new JScrollPane(resultTextArea);
        resultScroll.setOpaque(false);
        resultScroll.getViewport().setOpaque(false);
        resultScroll.setBorder(BorderFactory.createEmptyBorder());
        resultScroll.getVerticalScrollBar().setUnitIncrement(16);

        StudioTheme.RoundedPanel resultBox = new StudioTheme.RoundedPanel(
            12,
            StudioTheme.PANEL_ELEVATED,
            StudioTheme.PANEL_BORDER
        );
        resultBox.setLayout(new BorderLayout());
        resultBox.setBorder(new EmptyBorder(2, 2, 2, 2));
        resultBox.add(resultScroll, BorderLayout.CENTER);

        JPanel centerBox = new JPanel(new BorderLayout(0, 8));
        centerBox.setOpaque(false);
        centerBox.add(stepChipsScrollPane, BorderLayout.NORTH);
        centerBox.add(resultBox, BorderLayout.CENTER);

        panel.add(headerRow, BorderLayout.NORTH);
        panel.add(centerBox, BorderLayout.CENTER);
        return panel;
    }

    private JPanel buildPromptPanel() {
        StudioTheme.RoundedPanel panel = new StudioTheme.RoundedPanel(16, StudioTheme.PANEL_BG, StudioTheme.PANEL_BORDER);
        panel.setLayout(new BorderLayout(0, 10));
        panel.setBorder(new EmptyBorder(14, 14, 14, 14));

        JLabel title = new JLabel("Tujuan");
        title.setFont(StudioTheme.SANS_600);
        title.setForeground(StudioTheme.TEXT_PRIMARY);

        goalInputArea.setLineWrap(true);
        goalInputArea.setWrapStyleWord(true);
        goalInputArea.setBackground(StudioTheme.PANEL_ELEVATED);
        goalInputArea.setForeground(StudioTheme.TEXT_PRIMARY);
        goalInputArea.setCaretColor(StudioTheme.BLUE_BRIGHT);
        goalInputArea.setFont(StudioTheme.SANS_400);
        goalInputArea.setBorder(new EmptyBorder(10, 12, 10, 12));
        goalInputArea.setToolTipText("Tuliskan tujuan yang ingin dijalankan (Enter mengirim, Shift+Enter baris baru).");

        // Enter mengirim, Shift+Enter membuat baris baru
        goalInputArea.getInputMap().put(KeyStroke.getKeyStroke(KeyEvent.VK_ENTER, 0), "submit-goal");
        goalInputArea.getActionMap().put("submit-goal", new AbstractAction() {
            @Override
            public void actionPerformed(ActionEvent e) {
                if (!isRunning) {
                    handleRun();
                }
            }
        });
        goalInputArea.getInputMap().put(
            KeyStroke.getKeyStroke(KeyEvent.VK_ENTER, KeyEvent.SHIFT_DOWN_MASK),
            "insert-newline"
        );
        goalInputArea.getActionMap().put("insert-newline", new AbstractAction() {
            @Override
            public void actionPerformed(ActionEvent e) {
                goalInputArea.replaceSelection("\n");
            }
        });

        JScrollPane inputScroll = new JScrollPane(goalInputArea);
        inputScroll.setOpaque(false);
        inputScroll.getViewport().setOpaque(false);
        inputScroll.setBorder(BorderFactory.createEmptyBorder());

        StudioTheme.RoundedPanel inputBox = new StudioTheme.RoundedPanel(
            10,
            StudioTheme.PANEL_ELEVATED,
            StudioTheme.PANEL_BORDER
        );
        inputBox.setLayout(new BorderLayout());
        inputBox.setBorder(new EmptyBorder(2, 2, 2, 2));
        inputBox.add(inputScroll, BorderLayout.CENTER);

        JPanel actions = new JPanel(new FlowLayout(FlowLayout.RIGHT, 10, 0));
        actions.setOpaque(false);

        stopBtn = StudioTheme.createStyledButton("Berhenti", StudioTheme.ButtonVariant.DANGER_SOFT);
        stopBtn.setVisible(false);
        stopBtn.addActionListener(e -> handleStop());

        clearBtn = StudioTheme.createStyledButton("Bersihkan", StudioTheme.ButtonVariant.OUTLINE);
        clearBtn.addActionListener(e -> handleClear());

        runBtn = StudioTheme.createStyledButton("Jalankan", StudioTheme.ButtonVariant.PRIMARY);
        runBtn.addActionListener(e -> handleRun());

        actions.add(stopBtn);
        actions.add(clearBtn);
        actions.add(runBtn);

        panel.add(title, BorderLayout.NORTH);
        panel.add(inputBox, BorderLayout.CENTER);
        panel.add(actions, BorderLayout.SOUTH);
        return panel;
    }

    private void syncAgentInitialStatuses() {
        for (StudioModels.AgentItem ag : agents) {
            ag.workStartNano = 0L;
            ag.elapsedMs = 0L;
            ag.status = ag.active ? StudioModels.AgentStatus.SIAP : StudioModels.AgentStatus.NONAKTIF;
        }
    }

    private void onTimerTick() {
        if (isRunning && runStartNano > 0L) {
            long currentTotal = totalElapsedMs + Math.max(0L, (System.nanoTime() - runStartNano) / 1_000_000L);
            totalTimerLabel.setText(StudioModels.formatSeconds(currentTotal));
        }
        boolean anyWorking = false;
        for (StudioModels.AgentItem ag : agents) {
            if (ag.status == StudioModels.AgentStatus.BEKERJA) {
                anyWorking = true;
            }
        }
        if (anyWorking) {
            renderAgents();
        } else if (!isRunning) {
            uiTickTimer.stop();
        }
    }

    private void renderAgents() {
        boolean isZero = (mode == StudioModels.ExecutionMode.ZERO);
        zeroModeNoticeLabel.setVisible(isZero);
        addAgentFormPanel.setVisible(!isZero);

        styleModeButtons(isZero);

        agentListContainer.removeAll();
        for (StudioModels.AgentItem agent : agents) {
            boolean working = (agent.status == StudioModels.AgentStatus.BEKERJA);
            boolean inactive = (!agent.active || agent.status == StudioModels.AgentStatus.NONAKTIF || isZero);

            StudioTheme.RoundedPanel card = new StudioTheme.RoundedPanel(
                12,
                StudioTheme.PANEL_ELEVATED,
                working ? StudioTheme.BLUE_BRIGHT : StudioTheme.PANEL_BORDER
            );
            card.setBorderHighlight(working ? StudioTheme.BLUE_BRIGHT : StudioTheme.PANEL_BORDER, working);
            card.setLayout(new BorderLayout(0, 6));
            card.setBorder(new EmptyBorder(10, 12, 10, 12));
            card.setAlignmentX(LEFT_ALIGNMENT);

            Color nameColor = inactive ? StudioTheme.TEXT_SECONDARY : StudioTheme.TEXT_PRIMARY;
            Color roleColor = inactive ? new Color(125, 146, 181, 140) : StudioTheme.TEXT_SECONDARY;

            JPanel topRow = new JPanel(new BorderLayout(8, 0));
            topRow.setOpaque(false);
            JLabel nameLbl = new JLabel(agent.name);
            nameLbl.setFont(StudioTheme.SANS_600.deriveFont(14f));
            nameLbl.setForeground(nameColor);

            JLabel timerLbl = new JLabel(StudioModels.formatSeconds(agent.liveElapsedMs()));
            timerLbl.setFont(StudioTheme.MONO_500);
            timerLbl.setForeground(inactive ? StudioTheme.TEXT_SECONDARY : StudioTheme.BLUE_BRIGHT);
            topRow.add(nameLbl, BorderLayout.WEST);
            topRow.add(timerLbl, BorderLayout.EAST);

            JLabel statusLbl = new JLabel("Status: " + agent.status.label);
            statusLbl.setFont(StudioTheme.SANS_500.deriveFont(12f));
            statusLbl.setForeground(switch (agent.status) {
                case BEKERJA -> StudioTheme.BLUE_BRIGHT;
                case SELESAI -> StudioTheme.TEXT_PRIMARY;
                case GAGAL -> StudioTheme.DANGER_SOFT;
                default -> StudioTheme.TEXT_SECONDARY;
            });

            JTextArea roleArea = new JTextArea(agent.role);
            roleArea.setEditable(false);
            roleArea.setLineWrap(true);
            roleArea.setWrapStyleWord(true);
            roleArea.setOpaque(false);
            roleArea.setBorder(BorderFactory.createEmptyBorder());
            roleArea.setFont(StudioTheme.SANS_400.deriveFont(13f));
            roleArea.setForeground(roleColor);

            JPanel centerCol = new JPanel();
            centerCol.setOpaque(false);
            centerCol.setLayout(new BoxLayout(centerCol, BoxLayout.Y_AXIS));
            statusLbl.setAlignmentX(LEFT_ALIGNMENT);
            roleArea.setAlignmentX(LEFT_ALIGNMENT);
            centerCol.add(statusLbl);
            centerCol.add(Box.createVerticalStrut(4));
            centerCol.add(roleArea);

            JPanel bottomRow = new JPanel(new BorderLayout());
            bottomRow.setOpaque(false);
            bottomRow.setBorder(BorderFactory.createCompoundBorder(
                BorderFactory.createMatteBorder(1, 0, 0, 0, new Color(47, 123, 255, 31)),
                new EmptyBorder(6, 0, 0, 0)
            ));

            JCheckBox activeBox = new JCheckBox("Aktif", agent.active);
            activeBox.setOpaque(false);
            activeBox.setForeground(nameColor);
            activeBox.setFont(StudioTheme.SANS_500.deriveFont(12f));
            activeBox.setEnabled(!isRunning && !isZero);
            activeBox.addActionListener(e -> {
                agent.active = activeBox.isSelected();
                if (!isRunning) {
                    agent.status = agent.active ? StudioModels.AgentStatus.SIAP : StudioModels.AgentStatus.NONAKTIF;
                }
                renderAgents();
            });
            bottomRow.add(activeBox, BorderLayout.WEST);

            if (!agent.builtin) {
                JButton delBtn = StudioTheme.createStyledButton("Hapus agen", StudioTheme.ButtonVariant.DANGER_SOFT);
                delBtn.setBorder(new EmptyBorder(4, 10, 4, 10));
                delBtn.setEnabled(!isRunning);
                delBtn.addActionListener(e -> {
                    if (isRunning) return;
                    agents.removeIf(a -> a.id.equals(agent.id));
                    renderAgents();
                });
                bottomRow.add(delBtn, BorderLayout.EAST);
            }

            card.add(topRow, BorderLayout.NORTH);
            card.add(centerCol, BorderLayout.CENTER);
            card.add(bottomRow, BorderLayout.SOUTH);

            agentListContainer.add(card);
            agentListContainer.add(Box.createVerticalStrut(10));
        }

        agentListContainer.revalidate();
        agentListContainer.repaint();
    }

    private void styleModeButtons(boolean isZero) {
        modeZeroBtn.setForeground(isZero ? StudioTheme.TEXT_PRIMARY : StudioTheme.TEXT_SECONDARY);
        modeZeroBtn.setBackground(isZero ? StudioTheme.BLUE_MAIN : StudioTheme.PANEL_ELEVATED);
        modeZeroBtn.setOpaque(isZero);

        modeMultiBtn.setForeground(!isZero ? StudioTheme.TEXT_PRIMARY : StudioTheme.TEXT_SECONDARY);
        modeMultiBtn.setBackground(!isZero ? StudioTheme.BLUE_MAIN : StudioTheme.PANEL_ELEVATED);
        modeMultiBtn.setOpaque(!isZero);
    }

    private void renderLogs() {
        timelineContainer.removeAll();
        for (int i = 0; i < logs.size(); i++) {
            timelineContainer.add(new StudioTheme.TimelineItemPanel(logs.get(i), i == logs.size() - 1));
        }
        timelineContainer.revalidate();
        timelineContainer.repaint();
        SwingUtilities.invokeLater(() -> {
            if (logScrollPane != null) {
                var bar = logScrollPane.getVerticalScrollBar();
                bar.setValue(bar.getMaximum());
            }
        });
    }

    private void renderResultAndChips() {
        stepChipsContainer.removeAll();
        for (StudioModels.StepChipData chip : stepChips) {
            StudioTheme.RoundedPanel chipCard = new StudioTheme.RoundedPanel(
                10,
                StudioTheme.PANEL_ELEVATED,
                StudioTheme.PANEL_BORDER
            );
            chipCard.setLayout(new BorderLayout(0, 4));
            chipCard.setBorder(new EmptyBorder(8, 10, 8, 10));

            JLabel head = new JLabel(
                "Langkah " + chip.step + " - " + chip.agent + " (" + StudioModels.formatSeconds(chip.durationMs) + ")"
            );
            head.setFont(StudioTheme.MONO_500.deriveFont(12f));
            head.setForeground(StudioTheme.BLUE_BRIGHT);

            JTextArea body = new JTextArea(chip.output);
            body.setEditable(false);
            body.setLineWrap(true);
            body.setWrapStyleWord(true);
            body.setOpaque(false);
            body.setFont(StudioTheme.SANS_400.deriveFont(12.5f));
            body.setForeground(StudioTheme.TEXT_PRIMARY);
            body.setColumns(26);

            chipCard.add(head, BorderLayout.NORTH);
            chipCard.add(body, BorderLayout.CENTER);
            stepChipsContainer.add(chipCard);
        }
        boolean hasChips = !stepChips.isEmpty();
        stepChipsContainer.setVisible(hasChips);
        if (stepChipsScrollPane != null) {
            stepChipsScrollPane.setVisible(hasChips);
        }
        stepChipsContainer.revalidate();
        stepChipsContainer.repaint();

        if (!finalResultText.isEmpty()) {
            resultTextArea.setForeground(StudioTheme.TEXT_PRIMARY);
            resultTextArea.setText(finalResultText);
        } else if (isRunning) {
            resultTextArea.setText("");
        } else {
            resultTextArea.setForeground(StudioTheme.TEXT_SECONDARY);
            resultTextArea.setText("Belum ada hasil. Masukkan tujuan di bawah lalu klik Jalankan.");
        }
    }

    private void updateControlsState() {
        runBtn.setEnabled(!isRunning);
        runBtn.setText(isRunning ? "Berjalan" : "Jalankan");
        stopBtn.setVisible(isRunning);
        clearBtn.setEnabled(!isRunning);
        addAgentBtn.setEnabled(!isRunning);
        newAgentNameField.setEnabled(!isRunning);
        newAgentRoleField.setEnabled(!isRunning);
        renderAgents();
    }

    private void setHeaderStatus(String text, String variant) {
        headerStatusLabel.setText(text);
        switch (variant) {
            case "running" -> {
                headerStatusLabel.setForeground(StudioTheme.TEXT_PRIMARY);
                headerStatusPill.setFillColor(new Color(47, 123, 255, 66));
                headerStatusPill.setBorderHighlight(StudioTheme.BLUE_BRIGHT, true);
            }
            case "error" -> {
                headerStatusLabel.setForeground(StudioTheme.DANGER_SOFT);
                headerStatusPill.setFillColor(StudioTheme.DANGER_BG);
                headerStatusPill.setBorderHighlight(StudioTheme.DANGER_BORDER, false);
            }
            default -> {
                headerStatusLabel.setForeground(StudioTheme.BLUE_BRIGHT);
                headerStatusPill.setFillColor(new Color(47, 123, 255, 31));
                headerStatusPill.setBorderHighlight(new Color(125, 176, 255, 72), false);
            }
        }
    }

    private void addLog(String agent, String message, boolean isError) {
        String now = LocalTime.now().format(CLOCK_FMT);
        logs.add(new StudioModels.LogEntry(now, agent, message, isError));
        renderLogs();
    }

    private void switchMode(StudioModels.ExecutionMode nextMode) {
        if (nextMode == mode) return;
        if (isRunning) {
            headerFeedbackLabel.setText("Tidak dapat mengganti mode saat proses sedang berjalan.");
            return;
        }
        headerFeedbackLabel.setText("");
        mode = nextMode;
        renderAgents();
        addLog("sistem", "Mode diubah ke " + mode.label + ".", false);
    }

    private void handleAddAgent() {
        if (isRunning) return;
        String name = newAgentNameField.getText().trim();
        String role = newAgentRoleField.getText().trim();
        if (name.isEmpty() || role.isEmpty()) {
            headerFeedbackLabel.setText("Isi nama agen dan peran sebelum menambahkan.");
            return;
        }
        headerFeedbackLabel.setText("");
        agents.add(new StudioModels.AgentItem(
            "custom-" + System.nanoTime(),
            name,
            role,
            false
        ));
        newAgentNameField.setText("");
        newAgentRoleField.setText("");
        renderAgents();
    }

    private void handleRun() {
        if (isRunning) return;
        headerFeedbackLabel.setText("");
        copyFeedbackLabel.setText("");

        String goal = goalInputArea.getText().trim();
        if (goal.isEmpty()) {
            headerFeedbackLabel.setText("Masukkan tujuan terlebih dahulu sebelum menjalankan.");
            goalInputArea.requestFocusInWindow();
            return;
        }

        // Cek ketersediaan layanan AI di thread latar belakang sebelum memulai
        setHeaderStatus("Memeriksa layanan...", "running");
        runBtn.setEnabled(false);

        new Thread(() -> {
            PythonBridgeClient.HealthStatus health = bridgeClient.checkHealth();
            SwingUtilities.invokeLater(() -> {
                if (!health.available()) {
                    runBtn.setEnabled(true);
                    setHeaderStatus("Layanan tidak tersedia", "error");
                    headerFeedbackLabel.setText(health.message());
                    addLog("sistem", health.message(), true);
                    return;
                }
                startExecutionWithPython(goal);
            });
        }, "aaz-health-check").start();
    }

    private void startExecutionWithPython(String goal) {
        isRunning = true;
        activeToken = new StudioModels.CancellationToken();
        stepChips.clear();
        finalResultText = "";
        totalElapsedMs = 0L;
        runStartNano = System.nanoTime();
        totalTimerLabel.setText("00.0 dtk");

        syncAgentInitialStatuses();
        updateControlsState();
        renderResultAndChips();
        setHeaderStatus("Berjalan - " + mode.label, "running");
        uiTickTimer.start();

        activeRunId = bridgeClient.startRun(
            mode,
            goal,
            new ArrayList<>(agents),
            activeToken,
            new PythonBridgeClient.RunEventListener() {
                @Override
                public void onLog(String agent, String message, boolean isError) {
                    addLog(agent, message, isError);
                }

                @Override
                public void onAgentStatus(String agentId, StudioModels.AgentStatus status, long elapsedMs) {
                    for (StudioModels.AgentItem ag : agents) {
                        if (ag.id.equals(agentId)) {
                            ag.status = status;
                            if (status == StudioModels.AgentStatus.BEKERJA) {
                                ag.workStartNano = System.nanoTime();
                            } else {
                                ag.workStartNano = 0L;
                                if (elapsedMs >= 0L) {
                                    ag.elapsedMs = elapsedMs;
                                }
                            }
                            break;
                        }
                    }
                    renderAgents();
                }

                @Override
                public void onResultChunk(String text) {
                    finalResultText = text;
                    renderResultAndChips();
                }

                @Override
                public void onResultFinal(String text) {
                    finalResultText = text;
                    renderResultAndChips();
                }

                @Override
                public void onStepChip(int step, String agent, String output, long durationMs) {
                    stepChips.add(new StudioModels.StepChipData(step, agent, output, durationMs));
                    renderResultAndChips();
                }

                @Override
                public void onDone(long totalMs) {
                    finishRunState(totalMs, "Selesai", "default");
                }

                @Override
                public void onAborted(long totalMs) {
                    addLog("sistem", "Dihentikan oleh pengguna", true);
                    finishRunState(totalMs, "Dihentikan", "default");
                }

                @Override
                public void onError(String code, String message, long totalMs) {
                    headerFeedbackLabel.setText(message);
                    addLog("sistem", message, true);
                    finishRunState(totalMs, "Gagal", "error");
                }
            }
        );
    }

    private void finishRunState(long backendTotalMs, String statusLabel, String variant) {
        uiTickTimer.stop();
        if (backendTotalMs > 0L) {
            totalElapsedMs = backendTotalMs;
        } else if (runStartNano > 0L) {
            totalElapsedMs = Math.max(0L, (System.nanoTime() - runStartNano) / 1_000_000L);
        }
        runStartNano = 0L;
        totalTimerLabel.setText(StudioModels.formatSeconds(totalElapsedMs));

        for (StudioModels.AgentItem ag : agents) {
            if (ag.status == StudioModels.AgentStatus.BEKERJA) {
                ag.workStartNano = 0L;
                ag.status = StudioModels.AgentStatus.SIAP;
            }
        }
        isRunning = false;
        activeRunId = null;
        activeToken = null;
        setHeaderStatus(statusLabel, variant);
        updateControlsState();
    }

    private void handleStop() {
        if (!isRunning || activeToken == null || activeRunId == null) return;
        bridgeClient.cancelRun(activeRunId, activeToken);
    }

    private void handleClear() {
        if (isRunning) return;
        logs.clear();
        stepChips.clear();
        finalResultText = "";
        totalElapsedMs = 0L;
        runStartNano = 0L;
        totalTimerLabel.setText("00.0 dtk");
        copyFeedbackLabel.setText("");
        headerFeedbackLabel.setText("");
        setHeaderStatus("Siap", "default");
        syncAgentInitialStatuses();
        renderLogs();
        renderResultAndChips();
        renderAgents();
    }

    private void handleCopyResult() {
        copyFeedbackLabel.setText("");
        if (finalResultText.isEmpty()) {
            copyFeedbackLabel.setForeground(StudioTheme.DANGER_SOFT);
            copyFeedbackLabel.setText("Belum ada hasil untuk disalin.");
            return;
        }
        try {
            Toolkit.getDefaultToolkit()
                .getSystemClipboard()
                .setContents(new StringSelection(finalResultText), null);
            copyFeedbackLabel.setForeground(StudioTheme.BLUE_BRIGHT);
            copyFeedbackLabel.setText("Hasil disalin ke clipboard.");
        } catch (Exception ex) {
            copyFeedbackLabel.setForeground(StudioTheme.DANGER_SOFT);
            copyFeedbackLabel.setText("Gagal menyalin hasil ke clipboard.");
        }
    }

    public static void main(String[] args) {
        Path backendPath = args.length > 0
            ? Paths.get(args[0])
            : Paths.get("backend", "studio_backend.py");
        SwingUtilities.invokeLater(() -> new AgenticStudioApp(backendPath).setVisible(true));
    }
}
