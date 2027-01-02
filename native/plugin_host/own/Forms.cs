// Windows that plugins bring themselves, and the small ready-made ones that old plugins use.
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Drawing;
using System.Windows.Forms;
using PaintDotNet.ComponentModel;
using PaintDotNet.Effects;

namespace PaintDotNet
{
    public partial class PdnBaseForm : Form, IIsDisposed
    {
        public PdnBaseForm()
        {
            SuspendLayout();            // (nothing of the plugin's own class is there yet)
            AutoScaleDimensions = new SizeF(96, 96);
            AutoScaleMode = AutoScaleMode.Dpi;
            StartPosition = FormStartPosition.CenterScreen;
            ResumeLayout(false);
        }
        bool IIsDisposed.IsDisposed => IsDisposed;
        // (the frame of such a window has nothing special here)
        protected bool IsGlassSupported => false;
        protected bool IsGlassDesired { get; set; }
        public bool IsGlassEffectivelyEnabled => false;
        protected Padding GlassInset { get; set; }
        protected Padding? GlassCaptionDragInset { get; set; }
        public bool AutoHandleGlassRelatedOptimizations { get; set; }
        public bool ExtendClientIntoFrame { get; set; }
        public Padding ExtendedFramePadding => default;
        public static bool EnableAutoGlass { get; set; }
        public Rectangle GlassInsetTopRect => default;
        public Rectangle GlassInsetBottomRect => default;
        public bool IsShown { get; private set; }
        public bool EnableInstanceOpacity { get; set; } = true;
        public static bool EnableOpacity => true;
        public bool ForceActiveTitleBar { get; set; }
        public static bool IsAppThemeDark => false;
        public bool UseAppThemeColors { get; set; }
        public bool UseAppThemeBackColor { get; set; }
        public new double Opacity { get => base.Opacity; set => base.Opacity = value; }
        protected virtual bool UseSystemMenuFontInInitializeComponent => false;
        public bool IsNonClientActive => ContainsFocus;
        public bool CheckAccess() => !InvokeRequired;
        public void VerifyAccess() { if (InvokeRequired) throw new InvalidOperationException(); }
        public void RefreshGlass() { }
        public virtual void LoadResources() { }
        public bool RelayProcessCmdKey(ref Message msg, Keys keyData) => ProcessCmdKey(ref msg, keyData);
        public Size ClientSizeToWindowSize(Size s) => new(s.Width + Width - ClientSize.Width, s.Height + Height - ClientSize.Height);
        public Size WindowSizeToClientSize(Size s) => new(s.Width - Width + ClientSize.Width, s.Height - Height + ClientSize.Height);
        public Rectangle ClientBoundsToWindowBounds(Rectangle r) => new(PointToScreen(r.Location), r.Size);
        public void EnsureFormIsOnScreen()
        {
            var room = Screen.FromControl(this).WorkingArea;
            Location = new Point(Math.Max(room.Left, Math.Min(Left, room.Right - Width)), Math.Max(room.Top, Math.Min(Top, room.Bottom - Height)));
        }
        protected override void OnShown(EventArgs e) { IsShown = true; base.OnShown(e); }
        protected override void OnActivated(EventArgs e) => base.OnActivated(e);
        protected override void OnDeactivate(EventArgs e) => base.OnDeactivate(e);
        protected override void OnClosing(CancelEventArgs e) => base.OnClosing(e);
        protected override void OnLoad(EventArgs e) => base.OnLoad(e);
        protected override void OnLayout(LayoutEventArgs e) => base.OnLayout(e);
        protected override void Dispose(bool disposing) => base.Dispose(disposing);
        protected override void WndProc(ref Message m) => base.WndProc(ref m);
        protected override bool ProcessCmdKey(ref Message msg, Keys keyData) => base.ProcessCmdKey(ref msg, keyData);
    }

    public class PdnBaseDialog : PdnBaseForm
    {
        protected Button baseOkButton, baseCancelButton;
        public PdnBaseDialog()
        {
            baseOkButton = new Button { Text = "OK", FlatStyle = FlatStyle.System, DialogResult = DialogResult.OK };
            baseCancelButton = new Button { Text = "Cancel", FlatStyle = FlatStyle.System, DialogResult = DialogResult.Cancel };
            Controls.AddRange(new Control[] { baseOkButton, baseCancelButton });
            AcceptButton = baseOkButton; CancelButton = baseCancelButton;
            FormBorderStyle = FormBorderStyle.FixedDialog; MaximizeBox = MinimizeBox = ShowInTaskbar = false; StartPosition = FormStartPosition.CenterParent;
        }
        protected override void OnLayout(LayoutEventArgs e)
        {
            base.OnLayout(e);
            baseCancelButton.Location = new Point(ClientSize.Width - baseCancelButton.Width - 8, ClientSize.Height - baseCancelButton.Height - 8);
            baseOkButton.Location = new Point(baseCancelButton.Left - baseOkButton.Width - 8, baseCancelButton.Top);
        }
    }
}

namespace PaintDotNet.Effects
{
    public class EffectConfigDialog : PdnBaseForm, IEffectConfigForm
    {
        protected EffectConfigToken theEffectToken;
        PdnRegion _selection;
        Effect _effect;

        public EffectConfigDialog()
        {
            SuspendLayout();
            ClientSize = new Size(282, 253);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = MinimizeBox = ShowInTaskbar = false;
            Name = "EffectConfigDialog";
            ResumeLayout(false);
            InitialInitToken();
        }

        [Browsable(false), DesignerSerializationVisibility(DesignerSerializationVisibility.Hidden)]
        public IServiceProvider Services => _effect?.Services;
        [Browsable(false), DesignerSerializationVisibility(DesignerSerializationVisibility.Hidden)]
        public Surface EffectSourceSurface { get; set; }
        [Browsable(false), DesignerSerializationVisibility(DesignerSerializationVisibility.Hidden)]
        public PdnRegion Selection
        {
            get { if (_selection == null) { _selection = new PdnRegion(); _selection.MakeInfinite(); } return _selection; }
            set => _selection = value;
        }
        public PdnRegion GetSelectionAsPdnRegion() => Selection;
        [Browsable(false)]
        public EffectEnvironmentParameters EnvironmentParameters => _effect?.EnvironmentParameters;
        [Browsable(false), DesignerSerializationVisibility(DesignerSerializationVisibility.Hidden)]
        public Effect Effect
        {
            get => _effect;
            set
            {
                _effect = value;
                try { if (value?.Image is { } image) { using var plain = new Bitmap(image); Icon = Icon.FromHandle(plain.GetHicon()); } } catch { }
            }
        }
        [Browsable(false), DesignerSerializationVisibility(DesignerSerializationVisibility.Hidden)]
        public EffectConfigToken EffectToken
        {
            get => theEffectToken;
            set { theEffectToken = value; OnEffectTokenChanged(); InitDialogFromToken(); }
        }
        public event EventHandler EffectTokenChanged;
        protected virtual void OnEffectTokenChanged() => EffectTokenChanged?.Invoke(this, EventArgs.Empty);
        public void UpdateToken() => FinishTokenUpdate();
        public void FinishTokenUpdate() { InitTokenFromDialog(); OnEffectTokenChanged(); }
        protected virtual void InitialInitToken() { }
        protected virtual void InitDialogFromToken(EffectConfigToken effectTokenCopy) { }
        protected void InitDialogFromToken() { if (theEffectToken != null) InitDialogFromToken((EffectConfigToken)theEffectToken.Clone()); }
        protected virtual void InitTokenFromDialog() { }
        protected override void OnLoad(EventArgs e) { base.OnLoad(e); InitDialogFromToken(); FinishTokenUpdate(); }
        protected override void Dispose(bool disposing) => base.Dispose(disposing);

        EffectConfigToken IEffectConfigForm.Token { get => theEffectToken; set => EffectToken = value; }
        event EventHandler IEffectConfigForm.TokenChanged { add => EffectTokenChanged += value; remove => EffectTokenChanged -= value; }
        IEffect IEffectConfigForm.GetEffect() => _effect;
        void IEffectConfigForm.SetEffect(IEffect effect)
        {
            var it = (Effect)effect;
            EffectSourceSurface = it.EnvironmentParameters.SourceSurface;
            Selection = it.EnvironmentParameters.GetSelectionAsPdnRegion();
            Effect = it;
        }
        DialogResult IEffectConfigForm.ShowDialog(IWin32Window owner) => ShowDialog(owner);
    }

    public abstract class EffectConfigDialog<TEffect, TToken> : EffectConfigDialog where TEffect : Effect<TToken> where TToken : EffectConfigToken
    {
        protected EffectConfigDialog() { }
        [Browsable(false), DesignerSerializationVisibility(DesignerSerializationVisibility.Hidden)]
        public new TEffect Effect { get => (TEffect)base.Effect; set => base.Effect = value; }
        [Browsable(false), DesignerSerializationVisibility(DesignerSerializationVisibility.Hidden)]
        public new TToken EffectToken { get => (TToken)base.EffectToken; set => base.EffectToken = value; }
        protected abstract TToken CreateInitialToken();
        protected sealed override void InitialInitToken() => theEffectToken = CreateInitialToken();
        protected abstract void InitDialogFromToken(TToken effectTokenCopy);
        protected sealed override void InitDialogFromToken(EffectConfigToken effectTokenCopy) => InitDialogFromToken((TToken)effectTokenCopy);
        protected abstract void LoadIntoTokenFromDialog(TToken writeValuesHere);
        protected sealed override void InitTokenFromDialog() => LoadIntoTokenFromDialog((TToken)theEffectToken);
    }

    // The window of newer effects.
    public class EffectConfigForm : PdnBaseForm, IEffectConfigForm
    {
        EffectConfigToken _token;
        IEffect _effect;
        protected EffectConfigForm() { FormBorderStyle = FormBorderStyle.FixedDialog; MaximizeBox = MinimizeBox = ShowInTaskbar = false; }
        protected virtual bool UseAppThemeColorsDefault => false;
        public IServiceProvider Services => _effect?.Services;
        public IEffectEnvironment Environment => _effect?.Environment;
        public IEffect Effect => _effect;
        [Browsable(false), DesignerSerializationVisibility(DesignerSerializationVisibility.Hidden)]
        public EffectConfigToken Token
        {
            get => _token ??= OnCreateInitialToken();
            set { _token = value; if (IsHandleCreated) UpdateDialogFromToken(); OnTokenChanged(); }
        }
        public event EventHandler TokenChanged;
        protected virtual void OnTokenChanged() => TokenChanged?.Invoke(this, EventArgs.Empty);
        protected virtual EffectConfigToken OnCreateInitialToken() => null;
        protected void UpdateTokenFromDialog()
        {
            var made = (EffectConfigToken)Token.Clone();
            OnUpdateTokenFromDialog(made);
            _token = made;
            OnTokenChanged();
        }
        protected virtual void OnUpdateTokenFromDialog(EffectConfigToken dstToken) { }
        protected void UpdateDialogFromToken() => OnUpdateDialogFromToken((EffectConfigToken)Token?.Clone());
        protected virtual void OnUpdateDialogFromToken(EffectConfigToken token) { }
        protected sealed override void OnLoad(EventArgs e) { OnLoading(); base.OnLoad(e); UpdateDialogFromToken(); OnLoaded(); }
        protected virtual void OnLoading() { }
        protected virtual void OnLoaded() { }
        protected sealed override void Dispose(bool disposing) { OnDispose(disposing); base.Dispose(disposing); }
        protected virtual void OnDispose(bool disposing) { }
        IEffect IEffectConfigForm.GetEffect() => _effect;
        void IEffectConfigForm.SetEffect(IEffect effect) => _effect = effect;
        DialogResult IEffectConfigForm.ShowDialog(IWin32Window owner) => ShowDialog(owner);
    }
    public class EffectConfigForm2 : EffectConfigForm { protected EffectConfigForm2() { } public new IEffectEnvironment2 Environment => (IEffectEnvironment2)base.Environment; }

    public abstract class EffectConfigForm<TEffect, TToken> : EffectConfigForm2 where TEffect : class, IEffect where TToken : EffectConfigToken
    {
        protected EffectConfigForm() { }
        public new TEffect Effect => (TEffect)base.Effect;
        [Browsable(false), DesignerSerializationVisibility(DesignerSerializationVisibility.Hidden)]
        public new TToken Token { get => (TToken)base.Token; set => base.Token = value; }
        protected sealed override void OnUpdateTokenFromDialog(EffectConfigToken dstToken) => OnUpdateTokenFromDialog((TToken)dstToken);
        protected virtual void OnUpdateTokenFromDialog(TToken dstToken) { }
        protected sealed override void OnUpdateDialogFromToken(EffectConfigToken token) => OnUpdateDialogFromToken((TToken)token);
        protected virtual void OnUpdateDialogFromToken(TToken token) { }
    }

    // ------------------------------------------------------------------------------------- windows with one, two or three numbers
    sealed class Amount
    {
        public readonly Label Header = new() { AutoSize = false, Height = 16 };
        public readonly TrackBar Slider = new() { TickStyle = TickStyle.None, AutoSize = false, Height = 26 };
        public readonly NumericUpDown Number = new() { Width = 70, TextAlign = HorizontalAlignment.Right };
        public readonly Button Reset = new() { Text = "Reset", Width = 70, Height = 23, FlatStyle = FlatStyle.System };
        public event Action Changed;
        int _usual;
        public Amount()
        {
            Slider.Maximum = 100; Number.Maximum = 100;
            Slider.ValueChanged += (_, _) => { if (Number.Value != Slider.Value) { Number.Value = Slider.Value; Changed?.Invoke(); } };
            Number.ValueChanged += (_, _) => { if (Slider.Value != (int)Number.Value) { Slider.Value = (int)Number.Value; Changed?.Invoke(); } };
            Reset.Click += (_, _) => Value = _usual;
        }
        public int Usual { get => _usual; set { _usual = value; Value = value; } }
        public int Minimum { get => Slider.Minimum; set { Slider.Minimum = value; Number.Minimum = value; } }
        public int Maximum { get => Slider.Maximum; set { Slider.Maximum = value; Number.Maximum = value; } }
        public int Value { get => Slider.Value; set => Slider.Value = Math.Clamp(value, Slider.Minimum, Slider.Maximum); }
        public Control[] All => new Control[] { Header, Slider, Number, Reset };
        public void Place(int y) { Header.SetBounds(8, y, 262, 16); Slider.SetBounds(4, y + 18, 184, 26); Number.SetBounds(196, y + 18, 74, 23); Reset.SetBounds(196, y + 45, 74, 23); }
    }

    public abstract class AmountsDialog : EffectConfigDialog
    {
        protected Button okButton, cancelButton;
        internal readonly List<Amount> Amounts;
        readonly bool _ready;
        internal AmountsDialog(int count)
        {
            Amounts = new();
            for (int i = 0; i < count; i++)
            {
                var one = new Amount();
                one.Header.Text = "";
                one.Place(8 + i * 74);
                one.Changed += () => { if (_ready) FinishTokenUpdate(); };
                Amounts.Add(one);
                Controls.AddRange(one.All);
            }
            int bottom = 8 + count * 74 + 6;
            okButton = new Button { Text = "OK", FlatStyle = FlatStyle.System, Bounds = new Rectangle(108, bottom, 78, 25) };
            cancelButton = new Button { Text = "Cancel", FlatStyle = FlatStyle.System, Bounds = new Rectangle(192, bottom, 78, 25) };
            okButton.Click += (s, e) => OnOkButtonClicked(s, e);
            cancelButton.Click += (s, e) => OnCancelButtonClicked(s, e);
            Controls.AddRange(new Control[] { okButton, cancelButton });
            AcceptButton = okButton; CancelButton = cancelButton;
            ClientSize = new Size(278, bottom + 33);
            _ready = true;
            InitialInitToken();
        }
        protected virtual void OnOkButtonClicked(object sender, EventArgs e) { FinishTokenUpdate(); DialogResult = DialogResult.OK; Close(); }
        protected virtual void OnCancelButtonClicked(object sender, EventArgs e) { DialogResult = DialogResult.Cancel; Close(); }
    }

    public class AmountEffectConfigToken : EffectConfigToken
    {
        public int Amount { get; set; }
        public AmountEffectConfigToken(int amount) => Amount = amount;
        protected AmountEffectConfigToken(AmountEffectConfigToken copyMe) : base(copyMe) => Amount = copyMe.Amount;
        public override object Clone() => new AmountEffectConfigToken(this);
    }
    public abstract class AmountEffectConfigDialogBase : AmountsDialog
    {
        internal AmountEffectConfigDialogBase() : base(1) { }
        public int SliderInitialValue { get => Amounts[0].Usual; set { Amounts[0].Usual = value; FinishTokenUpdate(); } }
        public int SliderMinimum { get => Amounts[0].Minimum; set => Amounts[0].Minimum = value; }
        public int SliderMaximum { get => Amounts[0].Maximum; set => Amounts[0].Maximum = value; }
        public string SliderLabel { get => Amounts[0].Header.Text; set => Amounts[0].Header.Text = value; }
        public string SliderUnitsName { get; set; } = "";
        protected override void InitialInitToken() => theEffectToken = new AmountEffectConfigToken(Amounts == null ? 0 : Amounts[0].Usual);
        protected override void InitDialogFromToken(EffectConfigToken token) => Amounts[0].Value = ((AmountEffectConfigToken)token).Amount;
        protected override void InitTokenFromDialog() => ((AmountEffectConfigToken)theEffectToken).Amount = Amounts[0].Value;
    }
    public sealed class AmountEffectConfigDialog : AmountEffectConfigDialogBase { }

    public class TwoAmountsConfigToken : EffectConfigToken
    {
        public int Amount1 { get; set; }
        public int Amount2 { get; set; }
        public TwoAmountsConfigToken(int amount1, int amount2) { Amount1 = amount1; Amount2 = amount2; }
        public TwoAmountsConfigToken(TwoAmountsConfigToken copyMe) : base(copyMe) { Amount1 = copyMe.Amount1; Amount2 = copyMe.Amount2; }
        public override object Clone() => new TwoAmountsConfigToken(this);
    }
    public abstract class TwoAmountsConfigDialogBase : AmountsDialog
    {
        internal TwoAmountsConfigDialogBase(int count = 2) : base(count) { }
        public int Amount1Default { get => Amounts[0].Usual; set => Amounts[0].Usual = value; }
        public int Amount1Minimum { get => Amounts[0].Minimum; set => Amounts[0].Minimum = value; }
        public int Amount1Maximum { get => Amounts[0].Maximum; set => Amounts[0].Maximum = value; }
        public string Amount1Label { get => Amounts[0].Header.Text; set => Amounts[0].Header.Text = value; }
        public int Amount2Default { get => Amounts[1].Usual; set => Amounts[1].Usual = value; }
        public int Amount2Minimum { get => Amounts[1].Minimum; set => Amounts[1].Minimum = value; }
        public int Amount2Maximum { get => Amounts[1].Maximum; set => Amounts[1].Maximum = value; }
        public string Amount2Label { get => Amounts[1].Header.Text; set => Amounts[1].Header.Text = value; }
        protected override void InitialInitToken() => theEffectToken = new TwoAmountsConfigToken(Amounts?[0].Usual ?? 0, Amounts?[1].Usual ?? 0);
        protected override void InitDialogFromToken(EffectConfigToken token) { var t = (TwoAmountsConfigToken)token; Amounts[0].Value = t.Amount1; Amounts[1].Value = t.Amount2; }
        protected override void InitTokenFromDialog() { var t = (TwoAmountsConfigToken)theEffectToken; t.Amount1 = Amounts[0].Value; t.Amount2 = Amounts[1].Value; }
    }
    public sealed class TwoAmountsConfigDialog : TwoAmountsConfigDialogBase { }

    public class ThreeAmountsConfigToken : TwoAmountsConfigToken
    {
        public int Amount3 { get; set; }
        public ThreeAmountsConfigToken(int amount1, int amount2, int amount3) : base(amount1, amount2) => Amount3 = amount3;
        ThreeAmountsConfigToken(ThreeAmountsConfigToken copyMe) : base(copyMe) => Amount3 = copyMe.Amount3;
        public override object Clone() => new ThreeAmountsConfigToken(this);
    }
    public abstract class ThreeAmountsConfigDialogBase : TwoAmountsConfigDialogBase
    {
        internal ThreeAmountsConfigDialogBase() : base(3) { }
        public int Amount3Default { get => Amounts[2].Usual; set => Amounts[2].Usual = value; }
        public int Amount3Minimum { get => Amounts[2].Minimum; set => Amounts[2].Minimum = value; }
        public int Amount3Maximum { get => Amounts[2].Maximum; set => Amounts[2].Maximum = value; }
        public string Amount3Label { get => Amounts[2].Header.Text; set => Amounts[2].Header.Text = value; }
        protected override void InitialInitToken() => theEffectToken = new ThreeAmountsConfigToken(Amounts?[0].Usual ?? 0, Amounts?[1].Usual ?? 0, Amounts?[2].Usual ?? 0);
        protected override void InitDialogFromToken(EffectConfigToken token) { base.InitDialogFromToken(token); Amounts[2].Value = ((ThreeAmountsConfigToken)token).Amount3; }
        protected override void InitTokenFromDialog() { base.InitTokenFromDialog(); ((ThreeAmountsConfigToken)theEffectToken).Amount3 = Amounts[2].Value; }
    }
    public sealed class ThreeAmountsConfigDialog : ThreeAmountsConfigDialogBase { }
}
