<?php
require 'config.php';
function h($v){return htmlspecialchars((string)$v,ENT_QUOTES,'UTF-8');}
$keys=['student_id','first_name','last_name','project_title','email','phone','slot_id'];
$v=[]; foreach($keys as $k)$v[$k]=trim($_POST[$k]??'');
$errors=[];$message='';$confirm=false;
if($_SERVER['REQUEST_METHOD']==='POST'){
 if(!preg_match('/^[0-9]{8}$/',$v['student_id']))$errors['student_id']='Enter exactly 8 digits.';
 foreach(['first_name'=>'First name','last_name'=>'Last name'] as $k=>$label)
  if(!preg_match('/^[A-Za-z]+$/',$v[$k]))$errors[$k]="$label is required; letters only.";
 if($v['project_title']==='')$errors['project_title']='Project title is required.';
 $p=explode('@',$v['email']);
 if(count($p)!==2 || !preg_match('/^[A-Za-z0-9]+$/',$p[0]) || strlen($p[1])>80 ||
    !preg_match('/^[A-Za-z0-9]{1,20}(?:\.[A-Za-z0-9]{1,20})*$/',$p[1]))
  $errors['email']='Enter an email matching the assignment format.';
 if(!preg_match('/^[0-9]{3}-[0-9]{3}-[0-9]{4}$/',$v['phone']))$errors['phone']='Use 999-999-9999 format.';
 $sid=filter_var($v['slot_id'],FILTER_VALIDATE_INT);
 if(!$sid || !$pdo->query("SELECT id FROM demo_slots WHERE id=".(int)$sid)->fetch())$errors['slot_id']='Choose a valid time slot.';
 if(!$errors){
  $q=$pdo->prepare('SELECT slot_id FROM registrations WHERE student_id=?');$q->execute([$v['student_id']]);$old=$q->fetch();
  if($old && (int)$old['slot_id']===$sid)$message='You are already registered for this time slot.';
  elseif($old && empty($_POST['confirm_change']))$confirm=true;
  else try{
   $pdo->beginTransaction();
   $q=$pdo->prepare('SELECT capacity FROM demo_slots WHERE id=? FOR UPDATE');$q->execute([$sid]);$cap=$q->fetchColumn();
   $q=$pdo->prepare('SELECT COUNT(*) FROM registrations WHERE slot_id=?');$q->execute([$sid]);$used=(int)$q->fetchColumn();
   if($used >= (int)$cap)throw new RuntimeException('That session is fully booked. Choose another time.');
   if($old){
    $q=$pdo->prepare('UPDATE registrations SET first_name=?,last_name=?,project_title=?,email=?,phone=?,slot_id=? WHERE student_id=?');
    $q->execute([$v['first_name'],$v['last_name'],$v['project_title'],$v['email'],$v['phone'],$sid,$v['student_id']]);
   }else{
    $q=$pdo->prepare('INSERT INTO registrations(student_id,first_name,last_name,project_title,email,phone,slot_id) VALUES(?,?,?,?,?,?,?)');
    $q->execute([$v['student_id'],$v['first_name'],$v['last_name'],$v['project_title'],$v['email'],$v['phone'],$sid]);
   }
   $pdo->commit();$message=$old?'Your registration was changed successfully.':'Registration successful! Your seat is reserved.';
  }catch(Throwable $e){if($pdo->inTransaction())$pdo->rollBack();$message=$e->getMessage();}
 }
}
$slots=$pdo->query("SELECT s.*,s.capacity-COUNT(r.student_id) remaining FROM demo_slots s LEFT JOIN registrations r ON r.slot_id=s.id GROUP BY s.id ORDER BY s.slot_date,s.start_time")->fetchAll();
?>
<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Student Demo Registration</title><link rel="stylesheet" href="style.css"></head><body>
<header><a class="logo" href="index.php">DemoDay</a><nav><a class="active" href="index.php">Register</a><a href="registered.php">Registered Students</a></nav></header>
<main><p class="eyebrow">WEB TECHNOLOGY · PROJECT SHOWCASE</p><h1>Student Demo Registration</h1><p class="sub">Reserve one of six demonstration sessions. Each session has six seats.</p>
<?php if($message):?><div class="notice"><?=h($message)?></div><?php endif;?>
<?php if($errors):?><div class="notice error">Please correct the highlighted fields.</div><?php endif;?>
<?php if($confirm):?><section class="card"><h2>Already registered</h2><p>This ID already has a registration. Change it to the newly selected session? The current session will be replaced.</p><form method="post"><?php foreach($v as $k=>$val):?><input type="hidden" name="<?=h($k)?>" value="<?=h($val)?>"><?php endforeach;?><button name="confirm_change" value="1">Yes, change registration</button> <a class="button light" href="index.php">Keep current registration</a></form></section><?php endif;?>
<div class="columns"><section class="card"><h2>Your information</h2><form method="post">
<?php
$fields=['student_id'=>'Student ID','first_name'=>'First name','last_name'=>'Last name','project_title'=>'Project title','email'=>'Email address','phone'=>'Phone number'];
foreach($fields as $k=>$label):?>
<label for="<?=$k?>"><?=h($label)?></label><input id="<?=$k?>" name="<?=$k?>" value="<?=h($v[$k])?>" class="<?=isset($errors[$k])?'bad':''?>" <?= $k==='student_id'?'maxlength="8" inputmode="numeric"':''?> <?= $k==='phone'?'maxlength="12"':''?> placeholder="<?= $k==='student_id'?'8-digit ID':($k==='phone'?'999-999-9999':'')?>"><?php if(isset($errors[$k])):?><small><?=h($errors[$k])?></small><?php endif;?>
<?php endforeach;?>
<label for="slot_id">Choose a demonstration time</label><select id="slot_id" name="slot_id" class="<?=isset($errors['slot_id'])?'bad':''?>"><option value="">Select a time slot</option>
<?php foreach($slots as $s):$full=(int)$s['remaining']<=0;?><option value="<?=$s['id']?>" <?=$full?'disabled':''?> <?=((string)$s['id']===$v['slot_id'])?'selected':''?>><?=h(date('M j, Y',strtotime($s['slot_date'])))?> · <?=h(date('g:i A',strtotime($s['start_time'])))?>–<?=h(date('g:i A',strtotime($s['end_time'])))?> · <?=$full?'FULL':$s['remaining'].' seats remaining'?></option><?php endforeach;?>
</select><?php if(isset($errors['slot_id'])):?><small><?=h($errors['slot_id'])?></small><?php endif;?>
<button class="wide">Reserve my seat →</button></form><p class="hint">Student ID can have only one active registration.</p></section>
<aside class="card"><p class="eyebrow">LIVE AVAILABILITY</p><h2>Time slots</h2><p class="sub">Counts are read from the database each time this page loads.</p>
<?php foreach($slots as $s):$n=(int)$s['remaining'];?><div class="slot"><div class="between"><span><?=h(date('D, M j',strtotime($s['slot_date'])))?></span><b class="<?=$n<=0?'full':'open'?>"><?=$n<=0?'Fully booked':'Available'?></b></div><strong><?=h(date('g:i A',strtotime($s['start_time'])))?>–<?=h(date('g:i A',strtotime($s['end_time'])))?></strong><p><?=$n?> of <?=$s['capacity']?> seats remaining</p><div class="bar"><i style="width:<?=max(0,$n)/$s['capacity']*100?>%"></i></div></div><?php endforeach;?>
</aside></div><footer>DemoDay · Student Project Registration</footer></main></body></html>
