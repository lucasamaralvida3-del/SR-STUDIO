package br.com.srstudio.solicitacoes;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.*;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.widget.*;
import android.view.Gravity;

final class PremiumUi {
    /** Número com vírgula ou ponto. Só com o tipo "decimal" o Android joga a vírgula fora e "12,90" vira "1290". */
    static void decimal(android.widget.EditText field) {
        field.setKeyListener(android.text.method.DigitsKeyListener.getInstance("0123456789,."));
        field.setRawInputType(android.text.InputType.TYPE_CLASS_NUMBER | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
    }

    // As mesmas cores do SR Studio do PC (src/srstudio/app/design.py e shell_look.py).
    static final int BG=0xffeef2fe, PANEL=0xffffffff, PRIMARY=0xff2c4bfa, PRIMARY_SOFT=0xffeaeeff, ON_PRIMARY=0xffffffff;
    static final int TEXT=0xff152033, MUTED=0xff57647b, BORDER=0xffdce3f4, FIELD_EDGE=0xffc3cee8;
    static final int NAVY=0xff0b1c3f, NAVY_ACTIVE=0xff16295a, NAVY_TEXT=0xffffffff, NAVY_SOFT=0xffb7c3e3;
    static final int OK=0xff0b7a4d, OK_SOFT=0xffe9f8f1, WARN=0xff8a5200, WARN_SOFT=0xfffff5db, DANGER=0xffc81e1e, DANGER_SOFT=0xfffdecef;
    /** A cor de cada área, igual à do menu do PC. O ícone fica branco em cima. */
    static int tone(String area){
        switch(area){
            case "promocoes":return 0xffe5322d; case "atacado":return 0xff7c3aed; case "montador":return 0xff0891b2;
            case "manual":return 0xffca8a04; case "verduras":return 0xff4d7c0f; case "scanntech":return 0xff4338ca;
            case "clube":return 0xffbe185d; case "inicio":return 0xff1e4fd8; case "encartes":return 0xfff97316;
            case "biblioteca":return 0xff16a34a; case "central":return 0xff0ea5a4; case "oferta":return 0xffdb2777;
            case "ajustes":return 0xff64748b; default:return PRIMARY;
        }
    }
    static int dp(Context c,int n){return Math.round(n*c.getResources().getDisplayMetrics().density);}
    static GradientDrawable card(Context c, int color,int radius){
        GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(c,radius));
        if(color==PANEL)d.setStroke(dp(c,1),BORDER);return d;
    }
    static Drawable touch(Context c,int color,int radius){
        return new RippleDrawable(ColorStateList.valueOf(0x1f2c4bfa),card(c,color,radius),card(c,0xffffffff,radius));
    }
    static TextView text(Context c,String value,int size,int color,boolean bold){
        TextView t=new TextView(c);t.setText(value);t.setTextSize(size);t.setTextColor(color);t.setFontFeatureSettings("kern");if(bold)t.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));return t;
    }
    static void icon(Context c,TextView view,String kind,int tint,int size,boolean top){
        Drawable d=new LineIcon(kind,tint);d.setBounds(0,0,dp(c,size),dp(c,size));
        if(top)view.setCompoundDrawables(null,d,null,null);else view.setCompoundDrawablesRelative(d,null,null,null);
        view.setCompoundDrawablePadding(dp(c,8));
    }
    static Button tile(Context c,String value,String kind,boolean primary){
        Button b=new Button(c);b.setAllCaps(false);b.setText(value);b.setTextSize(14);b.setTextColor(primary?ON_PRIMARY:TEXT);
        b.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));b.setGravity(Gravity.CENTER);
        b.setPadding(dp(c,8),dp(c,10),dp(c,8),dp(c,10));b.setMinHeight(dp(c,54));
        b.setBackground(touch(c,primary?PRIMARY:PANEL,16));icon(c,b,kind,primary?ON_PRIMARY:PRIMARY,25,true);return b;
    }
    /** Quadradinho colorido da área com o ícone branco, como no menu do PC. */
    static ImageView badge(Context c,String kind,int tone,int size){
        ImageView v=new ImageView(c);int inside=dp(c,Math.round(size*.24f));v.setPadding(inside,inside,inside,inside);
        v.setImageDrawable(new LineIcon(kind,ON_PRIMARY));v.setBackground(card(c,tone,Math.round(size*.28f)));
        v.setImportantForAccessibility(android.view.View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        v.setLayoutParams(new LinearLayout.LayoutParams(dp(c,size),dp(c,size)));return v;
    }
    /** Linha de função: quadradinho colorido, nome, explicação curta e a seta. A linha inteira é o botão. */
    static LinearLayout row(Context c,String title,String detail,String kind,int tone,android.view.View.OnClickListener tap){
        LinearLayout row=new LinearLayout(c);row.setGravity(Gravity.CENTER_VERTICAL);row.setMinimumHeight(dp(c,68));
        row.setPadding(dp(c,14),dp(c,11),dp(c,14),dp(c,11));row.setBackground(touch(c,PANEL,16));
        row.addView(badge(c,kind,tone,42));
        LinearLayout words=new LinearLayout(c);words.setOrientation(LinearLayout.VERTICAL);words.setPadding(dp(c,13),0,dp(c,8),0);
        words.addView(text(c,title,16,TEXT,true));if(!detail.isEmpty())words.addView(text(c,detail,13,MUTED,false));
        row.addView(words,new LinearLayout.LayoutParams(0,-2,1));
        TextView go=text(c,"›",24,MUTED,false);go.setImportantForAccessibility(android.view.View.IMPORTANT_FOR_ACCESSIBILITY_NO);row.addView(go);
        row.setContentDescription(detail.isEmpty()?title:title+". "+detail);row.setClickable(true);row.setFocusable(true);row.setOnClickListener(tap);
        row.setAccessibilityDelegate(new android.view.View.AccessibilityDelegate(){
            @Override public void onInitializeAccessibilityNodeInfo(android.view.View host,android.view.accessibility.AccessibilityNodeInfo info){
                super.onInitializeAccessibilityNodeInfo(host,info);info.setClassName(Button.class.getName());
            }
        });return row;
    }
    /** Faixa azul-marinho do topo de cada tela, com o voltar, o quadradinho da área, o título e a explicação. */
    static LinearLayout header(android.app.Activity c,String title,String detail,String kind,int tone,boolean back){
        LinearLayout top=new LinearLayout(c);top.setGravity(Gravity.CENTER_VERTICAL);top.setBackgroundColor(NAVY);
        top.setPadding(dp(c,back?6:18),dp(c,12),dp(c,18),dp(c,14));
        if(back){
            TextView b=text(c,"‹",32,NAVY_TEXT,false);b.setGravity(Gravity.CENTER);b.setContentDescription("Voltar");b.setBackground(touch(c,NAVY,12));
            b.setOnClickListener(v->c.onBackPressed());top.addView(b,new LinearLayout.LayoutParams(dp(c,48),dp(c,48)));
        }
        top.addView(badge(c,kind,tone,40));
        LinearLayout words=new LinearLayout(c);words.setOrientation(LinearLayout.VERTICAL);words.setPadding(dp(c,12),0,0,0);
        words.addView(text(c,title,20,NAVY_TEXT,true));if(!detail.isEmpty())words.addView(text(c,detail,13,NAVY_SOFT,false));
        top.addView(words,new LinearLayout.LayoutParams(0,-2,1));return top;
    }
    /** Botão escrito: principal (azul cheio), secundário (branco com borda) ou de perigo. */
    static Button button(Context c,String value,String style){
        boolean main="main".equals(style),danger="danger".equals(style);
        Button b=new Button(c);b.setAllCaps(false);b.setText(value);b.setTextSize(15);b.setMinHeight(dp(c,50));b.setStateListAnimator(null);
        b.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));b.setTextColor(main?ON_PRIMARY:danger?DANGER:PRIMARY);
        b.setBackground(touch(c,main?PRIMARY:danger?DANGER_SOFT:PANEL,14));return b;
    }
    /** Campo de escrever, com borda que se vê no fundo branco. */
    static void field(EditText input){
        Context c=input.getContext();GradientDrawable d=new GradientDrawable();d.setColor(PANEL);d.setCornerRadius(dp(c,12));d.setStroke(dp(c,1),FIELD_EDGE);
        input.setBackground(d);input.setTextColor(TEXT);input.setHintTextColor(MUTED);input.setPadding(dp(c,14),dp(c,12),dp(c,14),dp(c,12));input.setMinHeight(dp(c,50));
    }
    /** Nome de um grupo de funções. */
    static TextView section(Context c,String value){TextView t=text(c,value,13,MUTED,true);t.setPadding(dp(c,4),dp(c,4),0,dp(c,2));return t;}
    static final class LineIcon extends Drawable {
        final String kind; final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
        LineIcon(String kind,int color){this.kind=kind;p.setColor(color);p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(1.7f);p.setStrokeCap(Paint.Cap.ROUND);p.setStrokeJoin(Paint.Join.ROUND);}
        private void line(Canvas c,float... v){Path path=new Path();path.moveTo(v[0],v[1]);for(int i=2;i<v.length;i+=2)path.lineTo(v[i],v[i+1]);c.drawPath(path,p);}
        @Override public void draw(Canvas c){c.save();c.translate(getBounds().left,getBounds().top);c.scale(getBounds().width()/24f,getBounds().height()/24f);
            switch(kind){
                case "scan":line(c,3,8,3,3,8,3);line(c,16,3,21,3,21,8);line(c,3,16,3,21,8,21);line(c,16,21,21,21,21,16);for(int x:new int[]{6,9,10,13,16,18})line(c,x,7,x,17);break;
                case "book":line(c,12,6,8,4,3,4,3,19,8,19,12,21,16,19,21,19,21,4,16,4,12,6,12,21);break;
                case "cart":line(c,2,3,5,3,8,16,19,16,22,7,6,7);c.drawCircle(9,20,1.4f,p);c.drawCircle(18,20,1.4f,p);break;
                case "history":c.drawCircle(12,12,8,p);line(c,12,7,12,12,16,14);line(c,3,3,3,9,8,9);break;
                case "home":line(c,3,10,12,3,21,10,19,10,19,21,14,21,14,15,10,15,10,21,5,21,5,10);break;
                case "settings":c.drawCircle(12,12,3,p);c.drawCircle(12,12,8,p);for(int i=0;i<8;i++){double a=i*Math.PI/4;line(c,12+(float)Math.cos(a)*8,12+(float)Math.sin(a)*8,12+(float)Math.cos(a)*11,12+(float)Math.sin(a)*11);}break;
                case "refresh":c.drawArc(4,4,20,20,30,140,false,p);c.drawArc(4,4,20,20,210,140,false,p);line(c,20,5,20,11,14,11);line(c,4,19,4,13,10,13);break;
                case "monitor":c.drawRoundRect(2,3,22,17,2,2,p);line(c,12,17,12,21);line(c,7,21,17,21);break;
                case "tag":line(c,3,3,12,3,21,12,12,21,3,12,3,3);c.drawCircle(7,7,1,p);break;
                case "box":line(c,12,2,22,7,22,17,12,22,2,17,2,7,12,2,12,12,22,7);line(c,2,7,12,12,12,22);break;
                case "share":c.drawCircle(18,5,2.6f,p);c.drawCircle(6,12,2.6f,p);c.drawCircle(18,19,2.6f,p);line(c,8.3f,10.7f,15.7f,6.4f);line(c,8.3f,13.3f,15.7f,17.6f);break;
                case "flyer":c.drawRoundRect(4,3,20,21,2,2,p);line(c,8,7,16,7);c.drawRoundRect(7,10,11,14,1,1,p);c.drawRoundRect(13,10,17,14,1,1,p);line(c,8,17.5f,16,17.5f);break;
                case "flash":line(c,13,2,5,13.5f,11,13.5f,10,22,19,10,12.5f,10,13,2);break;
                case "star":line(c,12,2,15,9,22,9,17,14,19,22,12,18,5,22,7,14,2,9,9,9,12,2);break;
                default:c.drawRoundRect(5,4,19,21,2,2,p);c.drawRoundRect(9,2,15,6,1,1,p);line(c,8,10,16,10);line(c,8,14,16,14);line(c,8,18,13,18);
            }c.restore();}
        @Override public void setAlpha(int alpha){p.setAlpha(alpha);}
        @Override public void setColorFilter(ColorFilter f){p.setColorFilter(f);}
        @Override public int getOpacity(){return PixelFormat.TRANSLUCENT;}
    }
}
