"""Open the skill in this archive. Keep learner progress in Documents."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
def start():
    root=Path(__file__).resolve().parent
    sys.path.insert(0,str(root))
    import manage
    manage.verify()
    sys.path.insert(0,str(manage.SRC/'scripts'))
    if sys.argv[1:2]==['suite']:
        import link_ui
        link_ui.main(suite=True)
        return
    if sys.argv[1:2]==['link']:
        import link_ui
        link_ui.main()
        return
    if sys.argv[1:2]==['project']:
        import project_ui
        project_ui.main()
        return
    import practice,practice_ui
    code=practice.course_id(sys.argv[1] if len(sys.argv)>1 and sys.argv[1]!='open' else 'P12')
    practice_ui.main(practice.DEF_HOME,code,practice.LOCAL)
if __name__=='__main__':
    try:start()
    except Exception as exc:
        import tkinter as tk
        from tkinter import messagebox
        t=tk.Tk();t.withdraw()
        messagebox.showerror('3DMine 设计与练习','启动失败。请先运行「检查插件.cmd」。\n'+str(exc),parent=t)
        t.destroy();sys.exit(1)

