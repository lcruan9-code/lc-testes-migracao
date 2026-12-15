package lcinspetor;

import java.awt.Component;
import java.awt.Container;
import java.awt.Dialog;
import java.awt.Frame;
import java.awt.KeyboardFocusManager;
import java.awt.Point;
import java.awt.Rectangle;
import java.awt.Window;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import javax.accessibility.AccessibleContext;
import javax.swing.AbstractButton;
import javax.swing.JComboBox;
import javax.swing.JComponent;
import javax.swing.JLabel;
import javax.swing.JList;
import javax.swing.JMenu;
import javax.swing.JMenuItem;
import javax.swing.JPasswordField;
import javax.swing.JTabbedPane;
import javax.swing.JTable;
import javax.swing.SwingUtilities;
import javax.swing.table.TableModel;
import javax.swing.text.JTextComponent;

/**
 * Agente Java (-javaagent) que expoe, SOMENTE LEITURA, a arvore de componentes Swing
 * do LC por um socket em 127.0.0.1. Protocolo: uma linha de comando -> uma linha JSON.
 * Comandos: "ping", "arvore". Nao executa acoes nem codigo arbitrario.
 * Campos de senha (JPasswordField) nunca tem o conteudo exposto.
 */
public final class Agente {
    static final int VERSAO = 2;
    static final int MAX_TEXTO = 400;
    static final int MAX_LINHAS_AMOSTRA = 5;
    static final int MAX_PROFUNDIDADE = 60;

    private Agente() {
    }

    public static void premain(String args) {
        iniciar(args);
    }

    public static void agentmain(String args) {
        iniciar(args);
    }

    static void iniciar(String args) {
        int porta = 47011;
        try {
            if (args != null && !args.trim().isEmpty()) {
                porta = Integer.parseInt(args.trim());
            }
        } catch (NumberFormatException e) {
            System.err.println("lc-inspetor: porta invalida, usando 47011");
        }
        final int p = porta;
        Thread t = new Thread(new Runnable() {
            public void run() {
                servir(p);
            }
        }, "lc-inspetor");
        t.setDaemon(true);
        t.start();
    }

    static void servir(int porta) {
        try (ServerSocket ss = new ServerSocket(porta, 5, InetAddress.getLoopbackAddress())) {
            while (true) {
                try (Socket s = ss.accept()) {
                    s.setSoTimeout(15000);
                    BufferedReader in = new BufferedReader(new InputStreamReader(s.getInputStream(), StandardCharsets.UTF_8));
                    String cmd = in.readLine();
                    String resp = responder(cmd == null ? "" : cmd.trim());
                    OutputStream out = s.getOutputStream();
                    out.write(resp.getBytes(StandardCharsets.UTF_8));
                    out.write('\n');
                    out.flush();
                } catch (Exception e) {
                    System.err.println("lc-inspetor: falha numa conexao: " + e);
                }
            }
        } catch (IOException e) {
            System.err.println("lc-inspetor: porta " + porta + " indisponivel: " + e);
        }
    }

    static String responder(String cmd) {
        if ("ping".equals(cmd)) {
            return "{\"ok\":true,\"versao\":" + VERSAO + ",\"java\":" + str(System.getProperty("java.version")) + "}";
        }
        if ("arvore".equals(cmd)) {
            FutureTask<String> tarefa = new FutureTask<String>(new java.util.concurrent.Callable<String>() {
                public String call() {
                    return arvore();
                }
            });
            SwingUtilities.invokeLater(tarefa);
            try {
                return tarefa.get(10, TimeUnit.SECONDS);
            } catch (Exception e) {
                return "{\"ok\":false,\"erro\":" + str("EDT ocupada ou falha: " + e) + "}";
            }
        }
        return "{\"ok\":false,\"erro\":\"comando desconhecido\"}";
    }

    static String arvore() {
        KeyboardFocusManager kfm = KeyboardFocusManager.getCurrentKeyboardFocusManager();
        Component foco = kfm.getFocusOwner();
        Window ativa = kfm.getActiveWindow();
        StringBuilder sb = new StringBuilder(64 * 1024);
        sb.append("{\"ok\":true,\"versao\":").append(VERSAO).append(",\"janelas\":[");
        boolean primeira = true;
        Window[] janelas = Window.getWindows();
        for (int i = 0; i < janelas.length; i++) {
            Window w = janelas[i];
            if (!w.isShowing()) {
                continue;
            }
            if (!primeira) {
                sb.append(',');
            }
            primeira = false;
            sb.append("{\"indice\":").append(i);
            sb.append(",\"titulo\":").append(str(tituloDe(w)));
            sb.append(",\"classe\":").append(str(w.getClass().getName()));
            sb.append(",\"base\":").append(str(baseSwing(w.getClass())));
            sb.append(",\"modal\":").append(w instanceof Dialog && ((Dialog) w).isModal());
            sb.append(",\"ativa\":").append(w == ativa);
            limites(sb, w);
            sb.append(",\"raiz\":");
            componente(sb, w, "w" + i, foco, 0);
            sb.append('}');
        }
        sb.append("]}");
        return sb.toString();
    }

    static String tituloDe(Window w) {
        if (w instanceof Frame) {
            return ((Frame) w).getTitle();
        }
        if (w instanceof Dialog) {
            return ((Dialog) w).getTitle();
        }
        return "";
    }

    static void componente(StringBuilder sb, Component c, String id, Component foco, int prof) {
        sb.append("{\"id\":").append(str(id));
        sb.append(",\"classe\":").append(str(c.getClass().getName()));
        sb.append(",\"base\":").append(str(baseSwing(c.getClass())));
        String nome = c.getName();
        if (nome != null) {
            sb.append(",\"nome\":").append(str(nome));
        }
        AccessibleContext ac = c.getAccessibleContext();
        if (ac != null) {
            if (ac.getAccessibleName() != null && !(c instanceof JPasswordField)) {
                sb.append(",\"acessivel\":").append(str(cortar(ac.getAccessibleName())));
            }
            if (ac.getAccessibleRole() != null) {
                sb.append(",\"papel\":").append(str(ac.getAccessibleRole().toDisplayString(java.util.Locale.ROOT)));
            }
        }
        sb.append(",\"visivel\":").append(c.isShowing());
        sb.append(",\"habilitado\":").append(c.isEnabled());
        if (c == foco) {
            sb.append(",\"foco\":true");
        }
        if (c instanceof JComponent && ((JComponent) c).getToolTipText() != null) {
            sb.append(",\"dica\":").append(str(cortar(((JComponent) c).getToolTipText())));
        }
        detalhes(sb, c);
        limites(sb, c);
        if (c instanceof Container && prof < MAX_PROFUNDIDADE) {
            Component[] filhos = ((Container) c).getComponents();
            boolean algum = false;
            for (int i = 0; i < filhos.length; i++) {
                if (!filhos[i].isVisible()) {
                    continue;
                }
                sb.append(algum ? "," : ",\"filhos\":[");
                algum = true;
                componente(sb, filhos[i], id + "/" + i, foco, prof + 1);
            }
            if (algum) {
                sb.append(']');
            }
        }
        sb.append('}');
    }

    static void detalhes(StringBuilder sb, Component c) {
        if (c instanceof JPasswordField) {
            sb.append(",\"senha\":true,\"preenchido\":").append(((JPasswordField) c).getPassword().length > 0);
            sb.append(",\"editavel\":").append(((JTextComponent) c).isEditable());
        } else if (c instanceof JTextComponent) {
            sb.append(",\"texto\":").append(str(cortar(((JTextComponent) c).getText())));
            sb.append(",\"editavel\":").append(((JTextComponent) c).isEditable());
        } else if (c instanceof JMenu) {
            JMenu m = (JMenu) c;
            sb.append(",\"texto\":").append(str(m.getText()));
            sb.append(",\"itens\":[");
            menuItens(sb, m, 0);
            sb.append(']');
        } else if (c instanceof AbstractButton) {
            AbstractButton b = (AbstractButton) c;
            sb.append(",\"texto\":").append(str(cortar(b.getText())));
            sb.append(",\"selecionado\":").append(b.isSelected());
        } else if (c instanceof JLabel) {
            sb.append(",\"texto\":").append(str(cortar(((JLabel) c).getText())));
        } else if (c instanceof JComboBox) {
            JComboBox<?> cb = (JComboBox<?>) c;
            Object sel = cb.getSelectedItem();
            sb.append(",\"texto\":").append(str(sel == null ? null : cortar(sel.toString())));
            sb.append(",\"itens_total\":").append(cb.getItemCount());
            sb.append(",\"editavel\":").append(cb.isEditable());
        } else if (c instanceof JTabbedPane) {
            abas(sb, (JTabbedPane) c);
        } else if (c instanceof JTable) {
            tabela(sb, (JTable) c);
        } else if (c instanceof JList) {
            sb.append(",\"itens_total\":").append(((JList<?>) c).getModel().getSize());
        }
    }

    static void menuItens(StringBuilder sb, JMenu m, int prof) {
        Component[] itens = m.getMenuComponents();
        boolean primeiro = true;
        for (int i = 0; i < itens.length; i++) {
            if (!(itens[i] instanceof JMenuItem)) {
                continue;
            }
            JMenuItem it = (JMenuItem) itens[i];
            if (!primeiro) {
                sb.append(',');
            }
            primeiro = false;
            sb.append("{\"texto\":").append(str(it.getText())).append(",\"habilitado\":").append(it.isEnabled());
            if (it instanceof JMenu && prof < 4) {
                sb.append(",\"itens\":[");
                menuItens(sb, (JMenu) it, prof + 1);
                sb.append(']');
            }
            sb.append('}');
        }
    }

    static void abas(StringBuilder sb, JTabbedPane t) {
        sb.append(",\"aba_selecionada\":").append(t.getSelectedIndex());
        sb.append(",\"abas\":[");
        Point origem = t.isShowing() ? t.getLocationOnScreen() : null;
        for (int i = 0; i < t.getTabCount(); i++) {
            if (i > 0) {
                sb.append(',');
            }
            sb.append("{\"texto\":").append(str(t.getTitleAt(i))).append(",\"habilitado\":").append(t.isEnabledAt(i));
            Rectangle r = t.getBoundsAt(i);
            if (origem != null && r != null) {
                sb.append(",\"x\":").append(origem.x + r.x).append(",\"y\":").append(origem.y + r.y);
                sb.append(",\"w\":").append(r.width).append(",\"h\":").append(r.height);
            }
            sb.append('}');
        }
        sb.append(']');
    }

    static void tabela(StringBuilder sb, JTable t) {
        TableModel m = t.getModel();
        sb.append(",\"linhas\":").append(t.getRowCount());
        sb.append(",\"altura_linha\":").append(t.getRowHeight());
        sb.append(",\"linha_selecionada\":").append(t.getSelectedRow());
        sb.append(",\"colunas\":[");
        for (int i = 0; i < t.getColumnCount(); i++) {
            if (i > 0) {
                sb.append(',');
            }
            sb.append(str(t.getColumnName(i)));
        }
        sb.append("],\"amostra\":[");
        int n = Math.min(t.getRowCount(), MAX_LINHAS_AMOSTRA);
        for (int r = 0; r < n; r++) {
            if (r > 0) {
                sb.append(',');
            }
            sb.append('[');
            for (int col = 0; col < t.getColumnCount(); col++) {
                if (col > 0) {
                    sb.append(',');
                }
                Object v = t.getValueAt(r, col);
                sb.append(str(v == null ? null : cortar(v.toString())));
            }
            sb.append(']');
        }
        sb.append(']');
        if (m != null) {
            sb.append(",\"modelo\":").append(str(m.getClass().getName()));
        }
    }

    static void limites(StringBuilder sb, Component c) {
        if (!c.isShowing()) {
            return;
        }
        try {
            Point p = c.getLocationOnScreen();
            sb.append(",\"x\":").append(p.x).append(",\"y\":").append(p.y);
            sb.append(",\"w\":").append(c.getWidth()).append(",\"h\":").append(c.getHeight());
        } catch (Exception e) {
            // componente saiu da tela durante a leitura: sem limites
        }
    }

    /** Classe Swing/AWT mais proxima na hierarquia (componentes do LC estendem as do Swing). */
    static String baseSwing(Class<?> k) {
        Class<?> atual = k;
        while (atual != null) {
            String n = atual.getName();
            if (n.startsWith("javax.swing.") || n.startsWith("java.awt.")) {
                return n;
            }
            atual = atual.getSuperclass();
        }
        return k.getName();
    }

    static String cortar(String s) {
        if (s == null) {
            return null;
        }
        return s.length() > MAX_TEXTO ? s.substring(0, MAX_TEXTO) + "..." : s;
    }

    static String str(String s) {
        if (s == null) {
            return "null";
        }
        StringBuilder sb = new StringBuilder(s.length() + 2);
        sb.append('"');
        for (int i = 0; i < s.length(); i++) {
            char ch = s.charAt(i);
            switch (ch) {
                case '"': sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                default:
                    if (ch < 0x20) {
                        sb.append(String.format("\\u%04x", (int) ch));
                    } else {
                        sb.append(ch);
                    }
            }
        }
        return sb.append('"').toString();
    }
}
