using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

namespace CordSwitchLauncher
{
    public static class Launcher
    {
        [STAThread]
        public static void Main()
        {
            string baseDir = AppDomain.CurrentDomain.BaseDirectory;
            string mainPy = Path.Combine(baseDir, "main.py");
            if (!File.Exists(mainPy))
            {
                MessageBox.Show(
                    "Entry script main.py was not found:\n" + mainPy,
                    "CordSwitch",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error);
                return;
            }

            string pythonw = FindPythonW();
            if (string.IsNullOrEmpty(pythonw))
            {
                MessageBox.Show(
                    "Python (pythonw.exe) was not found. Please install Python 3.11+.",
                    "CordSwitch",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error);
                return;
            }

            var psi = new ProcessStartInfo
            {
                FileName = pythonw,
                Arguments = "\"" + mainPy + "\"",
                WorkingDirectory = baseDir,
                UseShellExecute = false,
                CreateNoWindow = true
            };
            Process.Start(psi);
        }

        private static string FindPythonW()
        {
            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            string[] preferred = new string[]
            {
                Path.Combine(local, @"Programs\Python\Python313\pythonw.exe"),
                Path.Combine(local, @"Programs\Python\Python312\pythonw.exe"),
                Path.Combine(local, @"Programs\Python\Python311\pythonw.exe"),
                @"C:\Program Files\Python313\pythonw.exe"
            };

            for (int i = 0; i < preferred.Length; i++)
            {
                if (File.Exists(preferred[i]))
                    return preferred[i];
            }

            string pathEnv = Environment.GetEnvironmentVariable("PATH") ?? string.Empty;
            string[] parts = pathEnv.Split(';');
            for (int i = 0; i < parts.Length; i++)
            {
                string dir = parts[i].Trim();
                if (dir.Length == 0) continue;
                string cand = Path.Combine(dir, "pythonw.exe");
                if (File.Exists(cand)) return cand;
            }

            return null;
        }
    }
}
