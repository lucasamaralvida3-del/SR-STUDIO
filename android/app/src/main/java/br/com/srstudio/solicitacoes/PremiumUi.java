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

    static final int BG=0xff090f19, PANEL=0xff141e2c, GOLD=0xffe8b95e, TEXT=0xfff4f6fa, MUTED=0xffa7b2c3, BORDER=0xff2a3748;
    static int dp(Context c,int n){return Math.round(n*c.getResources().getDisplayMetrics().density);}
    static GradientDrawable card(Context c, int color,int radius){
        GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(c,radius));
        if(color==PANEL)d.setStroke(dp(c,1),BORDER);return d;
    }
    static Drawable touch(Context c,int color,int radius){
        return new RippleDrawable(ColorStateList.valueOf(0x22ffffff),card(c,color,radius),card(c,0xffffffff,radius));
    }
    static TextView text(Context c,String value,int size,int color,boolean bold){
        TextView t=new TextView(c);t.setText(value);t.setTextSize(size);t.setTextColor(color);t.setFontFeatureSettings("kern");if(bold)t.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));return t;
    }
    static void icon(Context c,TextView view,String kind,int tint,int size,boolean top){
        Drawable d=new LineIcon(kind,tint);d.setBounds(0,0,dp(c,size),dp(c,size));
        if(top)view.setCompoundDrawables(null,d,null,null);else view.setCompoundDrawablesRelative(d,null,null,null);
        view.setCompoundDrawablePadding(dp(c,8));
    }
    static Button tile(Context c,String value,String kind,boolean gold){
        Button b=new Button(c);b.setAllCaps(false);b.setText(value);b.setTextSize(14);b.setTextColor(gold?BG:TEXT);
        b.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));b.setGravity(Gravity.CENTER);
        b.setPadding(dp(c,8),dp(c,10),dp(c,8),dp(c,10));b.setMinHeight(dp(c,54));
        b.setBackground(touch(c,gold?GOLD:PANEL,16));icon(c,b,kind,gold?BG:GOLD,25,true);return b;
    }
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
